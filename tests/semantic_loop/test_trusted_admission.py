import json
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from fyralis.evidence import Evidence, EvidenceLedger, RevisionCapability
from fyralis.foundation import (
    HandleKind,
    ObjectId,
    PropositionId,
    RunHandle,
    RunId,
    SourceInstanceId,
    TenantId,
)
from fyralis.memory import (
    MemoryBindingDrift,
    MemoryLedger,
    MemoryObjectDrift,
    Remember,
    Replace,
    Retire,
    Support,
)
from fyralis.objects import (
    AddAliasRequest,
    BindEvidenceRequest,
    Mention,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
    ResolutionKind,
    SourceReferenceInput,
)
from fyralis.semantic_loop import (
    AdmissionContext,
    CitationAdmissionError,
    GroundingAdmissionError,
    HandleAdmissionError,
    InvestigateCall,
    IssuedEvidence,
    IssuedObject,
    IssuedProposition,
    RememberCall,
    ReplaceCall,
    RetireCall,
    SameAsCall,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryClosure,
    StateEntryEpistemicForm,
    StateEntryKeep,
    StateEntryRevision,
    TrustedAdmission,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.errors import (
    EquivalentCurrentPropositionAdmissionError,
    LifecycleAuthorityAdmissionError,
    ReferenceAdmissionError,
)
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateCloseDisposition,
    ObjectLocalStateEffect,
    ObjectLocalStateEntryHandle,
    ObjectLocalStateEntryRecord,
    ObjectLocalStateFormationContext,
    ObjectLocalStateHistoricalInput,
    ObjectLocalStateHistoricalVersion,
    ObjectLocalStateHistoryWindow,
    ObjectLocalStateRecord,
    ObjectLocalStateRevisionSupportMode,
    ObjectLocalStateSnapshot,
    ObjectLocalStateTarget,
    object_local_state_active_entry_set_digest,
)
from tests.evidence.conftest import candidate as evidence_candidate
from tests.evidence.conftest import source_descriptor
from tests.memory.conftest import principal, register_object


def _evidence_handle(token: str) -> RunHandle:
    return RunHandle(kind=HandleKind.EVIDENCE, token=token)


def _object_handle(token: str) -> RunHandle:
    return RunHandle(kind=HandleKind.OBJECT, token=token)


def _proposition_handle(token: str) -> RunHandle:
    return RunHandle(kind=HandleKind.PROPOSITION, token=token)


_COMPANYYEAR_PRONOUN_FIXTURE = (
    Path(__file__).parent / "fixtures" / "companyyear_v6_pronoun_six_action.json"
)


def commit_evidence(
    ledger: EvidenceLedger,
    tenant: TenantId,
    item: str,
    content: str,
    *,
    compartments: frozenset[str] = frozenset(),
) -> Evidence:
    """Synthetic governed records keep unrelated authority checks isolated from origin policy."""

    source = "memory-test-source"
    ledger.register_source(source_descriptor(tenant, source, RevisionCapability.IMMUTABLE_EVENT))
    candidate = evidence_candidate(
        tenant,
        source,
        item,
        "r1",
        content=content,
        compartments=compartments,
    ).model_copy(
        update={
            "attributes": (
                ("revision", "r1"),
                ("native_signal_type", "architecture_decisions.adr.decision"),
            )
        }
    )
    return ledger.append(candidate, f"evidence-{item}").evidence


def _commit_native_evidence(
    ledger: EvidenceLedger,
    tenant: TenantId,
    *,
    source: str,
    item: str,
    content: str,
    signal_type: str | None,
) -> Evidence:
    ledger.register_source(source_descriptor(tenant, source, RevisionCapability.IMMUTABLE_EVENT))
    candidate = evidence_candidate(
        tenant,
        source,
        item,
        "r1",
        content=content,
    ).model_copy(
        update={
            "attributes": (("revision", "r1"),)
            + (() if signal_type is None else (("native_signal_type", signal_type),))
        }
    )
    return ledger.append(candidate, f"native-{source}-{item}").evidence


def _context(
    tenant: TenantId,
    registry: ObjectRegistry,
    run: str,
    *,
    evidence: tuple[tuple[str, Evidence], ...],
    objects: tuple[tuple[str, ObjectId], ...],
    propositions: tuple[IssuedProposition, ...] = (),
    compartments: tuple[str, ...] = (),
    current_binding_ids: tuple[str, ...] = (),
    bound_objects_by_evidence_token: dict[str, tuple[ObjectId, ...]] | None = None,
    trigger_evidence_token: str | None = None,
    trigger_evidence_tokens: tuple[str, ...] = (),
    mutable_proposition_handles: tuple[RunHandle, ...] | None = None,
    corroboration_proposition_handles: tuple[RunHandle, ...] | None = None,
) -> AdmissionContext:
    visible_principal = principal(tenant, *compartments)
    all_object_ids = tuple(object_id for _, object_id in objects)
    bound_objects = (
        {token: all_object_ids for token, _ in evidence}
        if bound_objects_by_evidence_token is None
        else bound_objects_by_evidence_token
    )
    issued_objects: list[IssuedObject] = []
    for token, object_id in objects:
        registered = registry.get(tenant, object_id, visible_principal)
        assert registered is not None
        issued_objects.append(
            IssuedObject(
                handle=_object_handle(token),
                object_id=object_id,
                kind=registered.kind,
            )
        )
    mutable = (
        tuple(item.handle for item in propositions if item.is_current)
        if mutable_proposition_handles is None
        else mutable_proposition_handles
    )
    corroboration = (
        tuple(item.handle for item in propositions if item.is_current)
        if corroboration_proposition_handles is None
        else corroboration_proposition_handles
    )
    return AdmissionContext(
        tenant_id=tenant,
        semantic_run_id=RunId(run),
        principal=visible_principal,
        object_registry_version=registry.object_registry_version(tenant),
        current_binding_ids=current_binding_ids,
        evidence=tuple(
            IssuedEvidence(
                handle=_evidence_handle(token),
                evidence_id=item.evidence_id,
                bound_object_ids=bound_objects.get(token, ()),
            )
            for token, item in evidence
        ),
        objects=tuple(issued_objects),
        propositions=propositions,
        trigger_evidence_handles=(
            tuple(_evidence_handle(item) for item in trigger_evidence_tokens)
            if trigger_evidence_tokens
            else (
                ()
                if trigger_evidence_token is None
                else (_evidence_handle(trigger_evidence_token),)
            )
        ),
        mutable_proposition_handles=mutable,
        corroboration_proposition_handles=corroboration,
    )


def test_cited_finalization_binds_and_commits_clean_canonical_memory(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    maya = register_object(object_registry, tenant, "Maya Chen", "maya", kind=ObjectKind.PERSON)
    atlas = register_object(object_registry, tenant, "Atlas", "atlas")
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        "approval",
        "Maya Chen says Legal approved Atlas.",
    )
    context = _context(
        tenant,
        object_registry,
        "admission-run",
        evidence=(("e1", evidence),),
        objects=(("o1", maya.object_id), ("o2", atlas.object_id)),
        bound_objects_by_evidence_token={"e1": (maya.object_id, atlas.object_id)},
    )
    admission = TrustedAdmission(evidence_ledger, object_registry)
    bound = admission.bind(
        (RememberCall(statement="Maya Chen says Legal approved Atlas. ⟦e1⟧"),),
        context,
    )

    assert bound.batch.edits[0].model_dump(mode="json") == {
        "edit": "remember",
        "meaning": "Maya Chen says Legal approved Atlas.",
        "object_ids": sorted([maya.object_id, atlas.object_id]),
        "basis_evidence_ids": [evidence.evidence_id],
    }
    commit = memory_ledger.apply(bound.batch, bound.context)
    proposition = memory_ledger.get(tenant, commit.created_proposition_ids[0], principal(tenant))
    assert proposition is not None
    assert proposition.meaning == "Maya Chen says Legal approved Atlas."
    assert proposition.object_ids == frozenset({maya.object_id, atlas.object_id})
    assert proposition.basis_evidence_ids == frozenset({evidence.evidence_id})


def test_investigation_requires_trigger_seed_and_action_local_person_identity(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    maya = register_object(
        object_registry,
        tenant,
        "Maya Chen",
        "investigation-maya",
        kind=ObjectKind.PERSON,
    )
    atlas = register_object(object_registry, tenant, "Atlas", "investigation-atlas")
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        "investigation-trigger",
        "Atlas deployment stalled.",
    )
    context = _context(
        tenant,
        object_registry,
        "investigation-admission",
        evidence=(("e1", trigger),),
        objects=(("maya", maya.object_id), ("atlas", atlas.object_id)),
        bound_objects_by_evidence_token={"e1": (atlas.object_id,)},
        trigger_evidence_token="e1",
    )
    admission = TrustedAdmission(evidence_ledger, object_registry)
    call = InvestigateCall(
        focus_objects=(_object_handle("atlas"),),
        question="Why is Maya Chen blocking Atlas deployment?",
        materiality="If Maya Chen is blocking Atlas, ownership is materially unclear.",
        resolution_need="Obtain the later accountable review and linked native records.",
        seed_evidence_handles=(_evidence_handle("e1"),),
    )
    with pytest.raises(GroundingAdmissionError) as unauthorized:
        admission.bind_investigations((call,), context)
    assert unauthorized.value.code == "person_identity_not_authorized"

    authorized = context.model_copy(
        update={
            "evidence": (
                context.evidence[0].model_copy(
                    update={"bound_object_ids": (maya.object_id, atlas.object_id)}
                ),
            )
        }
    )
    effects = admission.bind_investigations((call,), authorized)
    assert effects[0].seed_evidence_ids == (trigger.evidence_id,)
    assert effects[0].normalized_question == ("why is maya chen blocking atlas deployment?")
    assert effects[0].focus_object_ids == (atlas.object_id,)

    invented_focus = call.model_copy(update={"focus_objects": (_object_handle("not-issued"),)})
    with pytest.raises(GroundingAdmissionError) as not_issued:
        admission.bind_investigations((invented_focus,), authorized)
    assert not_issued.value.code == "investigation_focus_not_issued"

    no_trigger = authorized.model_copy(update={"trigger_evidence_handles": ()})
    with pytest.raises(HandleAdmissionError, match="current trigger Evidence"):
        admission.bind_investigations((call,), no_trigger)


def test_object_state_derives_formation_evidence_with_contextual_owner(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    atlas = register_object(object_registry, tenant, "Atlas", "state-admission-atlas")
    nimbus = register_object(object_registry, tenant, "Nimbus", "state-admission-nimbus")
    old = commit_evidence(
        evidence_ledger,
        tenant,
        "state-admission-old",
        "Atlas deployment stalled during legal review.",
    )
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        "state-admission-trigger",
        "Atlas release stalled during finance review.",
    )
    unrelated = commit_evidence(
        evidence_ledger,
        tenant,
        "state-admission-unrelated",
        "Nimbus release stalled during finance review.",
    )
    context = _context(
        tenant,
        object_registry,
        "state-admission",
        evidence=(("old", old), ("trigger", trigger), ("other", unrelated)),
        objects=(("atlas", atlas.object_id), ("nimbus", nimbus.object_id)),
        bound_objects_by_evidence_token={
            "old": (atlas.object_id,),
            "trigger": (atlas.object_id,),
            "other": (nimbus.object_id,),
        },
        trigger_evidence_token="trigger",
    )
    target = ObjectLocalStateTarget(
        object_id=atlas.object_id,
        object_version=atlas.object_version,
    )
    admission = TrustedAdmission(evidence_ledger, object_registry)
    formation_context = ObjectLocalStateFormationContext(
        turn_request_digest="1" * 64,
        model_evidence_ids=(old.evidence_id, trigger.evidence_id, unrelated.evidence_id),
        trigger_evidence_ids=(trigger.evidence_id,),
        reconciliation_evidence_ids=(old.evidence_id, unrelated.evidence_id),
    )

    effects = admission.bind_object_states(
        (
            UpdateObjectStateCall(
                object=_object_handle("atlas"),
                add=(
                    StateEntryAdd(
                        dimension="delivery review status",
                        statement=(
                            "Atlas delivery has stalled during both legal and finance review."
                        ),
                        basis_evidence_handles=(
                            _evidence_handle("old"),
                            _evidence_handle("trigger"),
                        ),
                    ),
                ),
            ),
        ),
        context,
        ObjectLocalStateSnapshot(access_scope_digest="0" * 64, targets=(target,)),
        formation_context,
    )
    assert effects[0].supporting_evidence_ids == (old.evidence_id, trigger.evidence_id)

    hidden_history = formation_context.model_copy(
        update={
            "historical_state_inputs": (
                ObjectLocalStateHistoricalInput(
                    object_id=atlas.object_id,
                    state_version=1,
                    effect_digest="3" * 64,
                ),
            )
        }
    )
    with pytest.raises(ValueError, match="frozen State snapshot"):
        admission.bind_object_states(
            (
                UpdateObjectStateCall(
                    object=_object_handle("atlas"),
                    add=(
                        StateEntryAdd(
                            dimension="delivery review status",
                            statement="Atlas delivery remains stalled during finance review.",
                            basis_evidence_handles=(_evidence_handle("trigger"),),
                        ),
                    ),
                ),
            ),
            context,
            ObjectLocalStateSnapshot(access_scope_digest="0" * 64, targets=(target,)),
            hidden_history,
        )

    historical_digest = "3" * 64
    current_target = target.model_copy(
        update={
            "current": ObjectLocalStateRecord(
                object_id=atlas.object_id,
                object_version=atlas.object_version,
                state_version=2,
                summary="Atlas is in current finance review.",
                supporting_evidence_ids=(trigger.evidence_id,),
                effect_digest="4" * 64,
                created_at=datetime(2026, 8, 20, tzinfo=UTC),
            )
        }
    )
    history_snapshot = ObjectLocalStateSnapshot(
        access_scope_digest="0" * 64,
        targets=(current_target,),
        history_windows=(
            ObjectLocalStateHistoryWindow(
                object_id=atlas.object_id,
                anchor_versions=(1,),
                versions=(
                    ObjectLocalStateHistoricalVersion(
                        object_id=atlas.object_id,
                        state_version=1,
                        summary="Atlas previously stalled during legal review.",
                        effect_digest=historical_digest,
                        created_at=datetime(2026, 8, 19, tzinfo=UTC),
                    ),
                ),
                selection_receipt_digest="5" * 64,
            ),
        ),
    )
    exact_history = formation_context.model_copy(
        update={
            "historical_state_inputs": (
                ObjectLocalStateHistoricalInput(
                    object_id=atlas.object_id,
                    state_version=1,
                    effect_digest=historical_digest,
                ),
            )
        }
    )
    with_history = admission.bind_object_states(
        (
            UpdateObjectStateCall(
                object=_object_handle("atlas"),
                add=(
                    StateEntryAdd(
                        dimension="delivery review status",
                        statement="Atlas delivery remains stalled during finance review.",
                        basis_evidence_handles=(_evidence_handle("trigger"),),
                    ),
                ),
            ),
        ),
        context,
        history_snapshot,
        exact_history,
    )
    assert with_history[0].formation_context.historical_state_inputs == (
        ObjectLocalStateHistoricalInput(
            object_id=atlas.object_id,
            state_version=1,
            effect_digest=historical_digest,
        ),
    )

    changed_history = exact_history.model_copy(
        update={
            "historical_state_inputs": (
                ObjectLocalStateHistoricalInput(
                    object_id=atlas.object_id,
                    state_version=1,
                    effect_digest="6" * 64,
                ),
            )
        }
    )
    with pytest.raises(ValueError, match="frozen State snapshot"):
        admission.bind_object_states(
            (
                UpdateObjectStateCall(
                    object=_object_handle("atlas"),
                    add=(
                        StateEntryAdd(
                            dimension="delivery review status",
                            statement="Atlas delivery remains stalled during finance review.",
                            basis_evidence_handles=(_evidence_handle("trigger"),),
                        ),
                    ),
                ),
            ),
            context,
            history_snapshot,
            changed_history,
        )

    wrong_trigger = context.model_copy(
        update={"trigger_evidence_handles": (_evidence_handle("other"),)}
    )
    wrong_formation_context = formation_context.model_copy(
        update={
            "trigger_evidence_ids": (unrelated.evidence_id,),
            "reconciliation_evidence_ids": (old.evidence_id, trigger.evidence_id),
        }
    )
    admission.bind_object_states(
        (
            UpdateObjectStateCall(
                object=_object_handle("atlas"),
                add=(
                    StateEntryAdd(
                        dimension="deployment review status",
                        statement="Atlas deployment stalled during legal review.",
                        basis_evidence_handles=(_evidence_handle("old"),),
                    ),
                ),
            ),
        ),
        wrong_trigger,
        ObjectLocalStateSnapshot(access_scope_digest="0" * 64, targets=(target,)),
        wrong_formation_context,
    )


def test_object_state_add_allows_a_distinct_dimension_above_the_old_six_entry_limit(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    atlas = register_object(object_registry, tenant, "Atlas", "bounded-state-atlas")
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        "bounded-state-trigger",
        "Atlas now has a material regulatory blocker.",
    )
    context = _context(
        tenant,
        object_registry,
        "bounded-state",
        evidence=(("trigger", trigger),),
        objects=(("atlas", atlas.object_id),),
        bound_objects_by_evidence_token={"trigger": (atlas.object_id,)},
        trigger_evidence_token="trigger",
    )
    entries = tuple(
        ObjectLocalStateEntryRecord.model_construct(
            handle=ObjectLocalStateEntryHandle(token=f"entry-{index}"),
            entry_id=f"entry-{index}",
            entry_version=1,
            entry_version_id=f"version-{index}",
            dimension=f"material condition {index}",
            statement=f"Atlas has material condition {index}.",
            basis_evidence_ids=(trigger.evidence_id,),
            grounded_object_ids=(atlas.object_id,),
            predecessor_version_id=None,
            entry_version_digest="2" * 64,
            created_at=datetime(2026, 8, 23, tzinfo=UTC),
        )
        for index in range(6)
    )
    current = ObjectLocalStateRecord.model_construct(
        object_id=atlas.object_id,
        object_version=atlas.object_version,
        state_version=1,
        state_contract_version=2,
        summary="\n".join(item.statement for item in entries),
        supporting_evidence_ids=(trigger.evidence_id,),
        active_entry_version_ids=tuple(item.entry_version_id for item in entries),
        active_entry_set_digest=object_local_state_active_entry_set_digest(
            tuple(item.entry_version_id for item in entries)
        ),
        active_entries=entries,
        formation_context=None,
        formation_context_digest=None,
        effect_digest="4" * 64,
        created_at=datetime(2026, 8, 23, tzinfo=UTC),
    )
    target = ObjectLocalStateTarget(
        object_id=atlas.object_id,
        object_version=atlas.object_version,
        current=current,
    )
    snapshot = ObjectLocalStateSnapshot(access_scope_digest="0" * 64, targets=(target,))
    formation = ObjectLocalStateFormationContext(
        turn_request_digest="1" * 64,
        model_evidence_ids=(trigger.evidence_id,),
        trigger_evidence_ids=(trigger.evidence_id,),
    )
    addition = StateEntryAdd(
        dimension="regulatory blocker",
        statement="Atlas has a material regulatory blocker.",
        basis_evidence_handles=(_evidence_handle("trigger"),),
    )
    admission = TrustedAdmission(evidence_ledger, object_registry)

    effects = admission.bind_object_states(
        (UpdateObjectStateCall(object=_object_handle("atlas"), add=(addition,)),),
        context,
        snapshot,
        formation,
    )

    assert len(effects[0].active_entry_version_ids) == 7

    effects = admission.bind_object_states(
        (
            UpdateObjectStateCall(
                object=_object_handle("atlas"),
                add=(addition,),
                close=(
                    StateEntryClosure(
                        entry=entries[0].handle,
                        disposition=ObjectLocalStateCloseDisposition.NO_LONGER_CURRENT,
                        reason="Atlas no longer has material condition 0.",
                        basis_evidence_handles=(_evidence_handle("trigger"),),
                    ),
                ),
            ),
        ),
        context,
        snapshot,
        formation,
    )

    assert len(effects[0].active_entry_version_ids) == 6
    assert tuple(item.operation for item in effects[0].entry_mutations) == ("add", "close")

    with pytest.raises(ValueError, match="dimension already has an active entry"):
        admission.bind_object_states(
            (
                UpdateObjectStateCall(
                    object=_object_handle("atlas"),
                    add=(
                        StateEntryAdd(
                            dimension=entries[0].dimension,
                            statement="Atlas has a replacement value for material condition 0.",
                            basis_evidence_handles=(_evidence_handle("trigger"),),
                        ),
                    ),
                    close=(
                        StateEntryClosure(
                            entry=entries[0].handle,
                            disposition=ObjectLocalStateCloseDisposition.NO_LONGER_CURRENT,
                            reason="Atlas no longer has material condition 0.",
                            basis_evidence_handles=(_evidence_handle("trigger"),),
                        ),
                    ),
                ),
            ),
            context,
            snapshot,
            formation,
        )


def test_object_state_grounds_an_ambiguous_alias_only_when_basis_binding_is_unique(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    atlas = register_object(object_registry, tenant, "Atlas", "basis-grounding-atlas")
    expected = register_object(
        object_registry,
        tenant,
        "Elena Okafor 256",
        "basis-grounding-elena-256",
        kind=ObjectKind.PERSON,
    )
    other = register_object(
        object_registry,
        tenant,
        "Elena Okafor 371",
        "basis-grounding-elena-371",
        kind=ObjectKind.PERSON,
    )
    for index, person in enumerate((expected, other), start=1):
        object_registry.add_alias(
            AddAliasRequest(
                tenant_id=tenant,
                object_id=person.object_id,
                alias="Elena Okafor",
            ),
            f"basis-grounding-alias-{index}",
        )
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        "basis-grounding-evidence",
        "Elena Okafor 256 described Atlas as in review.",
    )
    target = ObjectLocalStateTarget(
        object_id=atlas.object_id,
        object_version=atlas.object_version,
        current=None,
    )
    snapshot = ObjectLocalStateSnapshot(access_scope_digest="0" * 64, targets=(target,))
    formation = ObjectLocalStateFormationContext(
        turn_request_digest="1" * 64,
        model_evidence_ids=(evidence.evidence_id,),
        trigger_evidence_ids=(evidence.evidence_id,),
    )
    addition = StateEntryAdd(
        dimension="execution assessment",
        statement="Elena Okafor described Atlas as in review.",
        basis_evidence_handles=(_evidence_handle("trigger"),),
    )
    admission = TrustedAdmission(evidence_ledger, object_registry)

    uniquely_bound = _context(
        tenant,
        object_registry,
        "basis-grounding-unique",
        evidence=(("trigger", evidence),),
        objects=(
            ("atlas", atlas.object_id),
            ("expected", expected.object_id),
            ("other", other.object_id),
        ),
        bound_objects_by_evidence_token={
            "trigger": (atlas.object_id, expected.object_id),
        },
        trigger_evidence_token="trigger",
    )
    effect = admission.bind_object_states(
        (UpdateObjectStateCall(object=_object_handle("atlas"), add=(addition,)),),
        uniquely_bound,
        snapshot,
        formation,
    )[0]

    assert expected.object_id in effect.entry_mutations[0].grounded_object_ids
    assert other.object_id not in effect.entry_mutations[0].grounded_object_ids

    multiply_bound = uniquely_bound.model_copy(
        update={
            "evidence": (
                uniquely_bound.evidence[0].model_copy(
                    update={
                        "bound_object_ids": (
                            atlas.object_id,
                            expected.object_id,
                            other.object_id,
                        )
                    }
                ),
            )
        }
    )
    with pytest.raises(GroundingAdmissionError) as ambiguous:
        admission.bind_object_states(
            (UpdateObjectStateCall(object=_object_handle("atlas"), add=(addition,)),),
            multiply_bound,
            snapshot,
            formation,
        )
    assert ambiguous.value.code == "ambiguous_object"
    assert ambiguous.value.spans == ("Elena Okafor",)


def test_native_signal_authority_bounds_state_epistemic_form(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    atlas = register_object(object_registry, tenant, "Atlas", "epistemic-atlas")
    meeting_one = _commit_native_evidence(
        evidence_ledger,
        tenant,
        source="zoom-one",
        item="meeting-one",
        content="A participant committed to approve Atlas on Friday.",
        signal_type="meeting_transcript.recording.transcript.summary",
    )
    meeting_two_same_source = _commit_native_evidence(
        evidence_ledger,
        tenant,
        source="zoom-one",
        item="meeting-two",
        content="Another meeting summary records the commitment to approve Atlas on Friday.",
        signal_type="meeting_transcript.recording.transcript.summary",
    )
    independent_report = _commit_native_evidence(
        evidence_ledger,
        tenant,
        source="slack-two",
        item="chat-one",
        content=(
            "A Slack participant independently records the commitment to approve Atlas on Friday."
        ),
        signal_type="team_chat.events_api.message.event.text",
    )
    monitoring = _commit_native_evidence(
        evidence_ledger,
        tenant,
        source="datadog-one",
        item="monitor-one",
        content="Atlas error rate is currently elevated.",
        signal_type="monitoring.event.text",
    )
    target = ObjectLocalStateTarget(
        object_id=atlas.object_id,
        object_version=atlas.object_version,
    )
    snapshot = ObjectLocalStateSnapshot(access_scope_digest="0" * 64, targets=(target,))
    admission = TrustedAdmission(evidence_ledger, object_registry)

    def bind(
        run: str,
        evidence: tuple[tuple[str, Evidence], ...],
        addition: StateEntryAdd,
    ):  # type: ignore[no-untyped-def]
        handles = tuple(token for token, _ in evidence)
        context = _context(
            tenant,
            object_registry,
            run,
            evidence=evidence,
            objects=(("atlas", atlas.object_id),),
            bound_objects_by_evidence_token={token: (atlas.object_id,) for token in handles},
            trigger_evidence_tokens=handles,
        )
        formation = ObjectLocalStateFormationContext(
            turn_request_digest="1" * 64,
            model_evidence_ids=tuple(item.evidence_id for _, item in evidence),
            trigger_evidence_ids=tuple(item.evidence_id for _, item in evidence),
        )
        return admission.bind_object_states(
            (UpdateObjectStateCall(object=_object_handle("atlas"), add=(addition,)),),
            context,
            snapshot,
            formation,
        )[0]

    with pytest.raises(GroundingAdmissionError, match="object_state_epistemic_overclaim"):
        bind(
            "meeting-overclaim",
            (("meeting", meeting_one),),
            StateEntryAdd(
                epistemic_form=StateEntryEpistemicForm.GOVERNING_FACT,
                dimension="delivery condition",
                statement="Atlas will be approved on Friday.",
                basis_evidence_handles=(_evidence_handle("meeting"),),
            ),
        )

    attributed = bind(
        "meeting-attributed",
        (("meeting", meeting_one),),
        StateEntryAdd(
            epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
            dimension="delivery condition",
            statement="The meeting records a commitment to approve Atlas on Friday.",
            basis_evidence_handles=(_evidence_handle("meeting"),),
        ),
    )
    assert attributed.entry_mutations[0].statement == (
        "Attributed report: The meeting records a commitment to approve Atlas on Friday."
    )

    with pytest.raises(
        GroundingAdmissionError,
        match="object_state_synthesis_requires_independent_sources",
    ):
        bind(
            "same-source-synthesis",
            (("first", meeting_one), ("second", meeting_two_same_source)),
            StateEntryAdd(
                epistemic_form=StateEntryEpistemicForm.QUALIFIED_SYNTHESIS,
                dimension="delivery condition",
                statement="Available records agree on the commitment to approve Atlas on Friday.",
                basis_evidence_handles=(
                    _evidence_handle("first"),
                    _evidence_handle("second"),
                ),
            ),
        )

    synthesized = bind(
        "independent-synthesis",
        (("meeting", meeting_one), ("chat", independent_report)),
        StateEntryAdd(
            epistemic_form=StateEntryEpistemicForm.QUALIFIED_SYNTHESIS,
            dimension="delivery condition",
            statement="Available records agree on the commitment to approve Atlas on Friday.",
            basis_evidence_handles=(
                _evidence_handle("meeting"),
                _evidence_handle("chat"),
            ),
        ),
    )
    assert synthesized.entry_mutations[0].statement == (
        "Qualified synthesis: Available records agree on the commitment to approve Atlas on Friday."
    )

    governed = bind(
        "monitoring-governed",
        (("monitoring", monitoring),),
        StateEntryAdd(
            epistemic_form=StateEntryEpistemicForm.GOVERNING_FACT,
            dimension="observed error rate",
            statement="Atlas currently has an elevated monitored error rate.",
            basis_evidence_handles=(_evidence_handle("monitoring"),),
        ),
    )
    assert governed.entry_mutations[0].statement == (
        "Atlas currently has an elevated monitored error rate."
    )


def test_extend_synthesis_counts_independent_predecessor_support(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    atlas = register_object(object_registry, tenant, "Atlas", "extend-synthesis-atlas")
    prior_report = _commit_native_evidence(
        evidence_ledger,
        tenant,
        source="zoom-prior",
        item="meeting-prior",
        content="A meeting participant reports that Atlas is queued.",
        signal_type="meeting_transcript.recording.transcript.summary",
    )
    current_report = _commit_native_evidence(
        evidence_ledger,
        tenant,
        source="slack-current",
        item="message-current",
        content="A Slack participant reports that Atlas is blocked.",
        signal_type="team_chat.events_api.message.event.text",
    )
    entry = ObjectLocalStateEntryRecord(
        handle=ObjectLocalStateEntryHandle(token="atlas-status"),
        entry_id="atlas-status",
        entry_version=1,
        entry_version_id="atlas-status-v1",
        dimension="reported delivery status",
        statement="Attributed report: A meeting participant reports that Atlas is queued.",
        basis_evidence_ids=(prior_report.evidence_id,),
        grounded_object_ids=(atlas.object_id,),
        support_evidence_ids=(prior_report.evidence_id,),
        support_grounded_object_ids=(atlas.object_id,),
        entry_version_digest="2" * 64,
        created_at=datetime(2026, 9, 1, tzinfo=UTC),
    )
    current = ObjectLocalStateRecord.model_construct(
        object_id=atlas.object_id,
        object_version=atlas.object_version,
        state_version=1,
        state_contract_version=2,
        summary=entry.statement,
        supporting_evidence_ids=(prior_report.evidence_id,),
        active_entry_version_ids=(entry.entry_version_id,),
        active_entry_set_digest=object_local_state_active_entry_set_digest(
            (entry.entry_version_id,)
        ),
        active_entries=(entry,),
        formation_context=None,
        formation_context_digest=None,
        effect_digest="3" * 64,
        created_at=datetime(2026, 9, 1, tzinfo=UTC),
    )
    context = _context(
        tenant,
        object_registry,
        "extend-synthesis",
        evidence=(("current", current_report),),
        objects=(("atlas", atlas.object_id),),
        bound_objects_by_evidence_token={"current": (atlas.object_id,)},
        trigger_evidence_token="current",
    )
    effect = TrustedAdmission(evidence_ledger, object_registry).bind_object_states(
        (
            UpdateObjectStateCall(
                object=_object_handle("atlas"),
                revise=(
                    StateEntryRevision(
                        entry=entry.handle,
                        support_mode=ObjectLocalStateRevisionSupportMode.EXTEND,
                        epistemic_form=StateEntryEpistemicForm.QUALIFIED_SYNTHESIS,
                        statement=(
                            "Atlas's reported delivery status is unresolved: a meeting participant "
                            "reports that Atlas is queued, while a Slack participant reports that "
                            "Atlas is blocked."
                        ),
                        basis_evidence_handles=(_evidence_handle("current"),),
                    ),
                ),
            ),
        ),
        context,
        ObjectLocalStateSnapshot(
            access_scope_digest="0" * 64,
            targets=(
                ObjectLocalStateTarget(
                    object_id=atlas.object_id,
                    object_version=atlas.object_version,
                    current=current,
                ),
            ),
        ),
        ObjectLocalStateFormationContext(
            turn_request_digest="4" * 64,
            model_evidence_ids=(current_report.evidence_id,),
            trigger_evidence_ids=(current_report.evidence_id,),
        ),
    )[0]

    mutation = effect.entry_mutations[0]
    assert mutation.support_mode == ObjectLocalStateRevisionSupportMode.EXTEND
    assert mutation.basis_evidence_ids == (current_report.evidence_id,)
    assert mutation.statement.startswith("Qualified synthesis: Atlas's reported delivery status")


def test_object_state_admission_repairs_weak_temporal_updates_before_persistence(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    atlas = register_object(object_registry, tenant, "Atlas", "temporal-admission-atlas")
    current_time = datetime(2026, 8, 20, tzinfo=UTC)

    def append(
        source: str,
        item: str,
        revision: str,
        occurred_at: datetime,
        *,
        predecessor: str | None = None,
        attributes: tuple[tuple[str, str], ...] = (),
    ) -> Evidence:
        capability = (
            RevisionCapability.PATCH_PREDECESSOR_CHAIN
            if predecessor is not None or source == "temporal-admission-current"
            else RevisionCapability.IMMUTABLE_EVENT
        )
        evidence_ledger.register_source(source_descriptor(tenant, source, capability))
        value = evidence_candidate(
            tenant,
            source,
            item,
            revision,
            order=2 if predecessor is not None else 1,
            predecessor=predecessor,
            content=f"Atlas status from {source}.",
        ).model_copy(
            update={
                "source_created_at": occurred_at,
                "source_updated_at": occurred_at,
                "attributes": (
                    ("native_signal_type", "architecture_decisions.adr.decision"),
                    *attributes,
                ),
            }
        )
        return evidence_ledger.append(value, f"temporal-admission-{source}-{revision}").evidence

    current_evidence = append(
        "temporal-admission-current",
        "status",
        "r1",
        current_time,
    )
    entry = ObjectLocalStateEntryRecord(
        handle=ObjectLocalStateEntryHandle(token="atlas-status"),
        entry_id="atlas-status",
        entry_version=1,
        entry_version_id="atlas-status-v1",
        dimension="delivery status",
        statement="Atlas is currently in review.",
        basis_evidence_ids=(current_evidence.evidence_id,),
        grounded_object_ids=(atlas.object_id,),
        entry_version_digest="2" * 64,
        created_at=current_time,
        effective_at=current_time,
    )
    current = ObjectLocalStateRecord.model_construct(
        object_id=atlas.object_id,
        object_version=atlas.object_version,
        state_version=1,
        state_contract_version=2,
        summary=entry.statement,
        supporting_evidence_ids=(current_evidence.evidence_id,),
        active_entry_version_ids=(entry.entry_version_id,),
        active_entry_set_digest=object_local_state_active_entry_set_digest(
            (entry.entry_version_id,)
        ),
        active_entries=(entry,),
        formation_context=None,
        formation_context_digest=None,
        effect_digest="3" * 64,
        created_at=current_time,
    )
    snapshot = ObjectLocalStateSnapshot(
        access_scope_digest="0" * 64,
        targets=(
            ObjectLocalStateTarget(
                object_id=atlas.object_id,
                object_version=atlas.object_version,
                current=current,
            ),
        ),
    )
    admission = TrustedAdmission(evidence_ledger, object_registry)

    def bind(candidate_evidence: Evidence, run_id: str) -> None:
        context = _context(
            tenant,
            object_registry,
            run_id,
            evidence=(("candidate", candidate_evidence),),
            objects=(("atlas", atlas.object_id),),
            bound_objects_by_evidence_token={"candidate": (atlas.object_id,)},
            trigger_evidence_token="candidate",
        )
        admission.bind_object_states(
            (
                UpdateObjectStateCall(
                    object=_object_handle("atlas"),
                    revise=(
                        StateEntryRevision(
                            entry=entry.handle,
                            support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                            statement="Atlas is currently blocked.",
                            basis_evidence_handles=(_evidence_handle("candidate"),),
                        ),
                    ),
                ),
            ),
            context,
            snapshot,
            ObjectLocalStateFormationContext(
                turn_request_digest="4" * 64,
                model_evidence_ids=(candidate_evidence.evidence_id,),
                trigger_evidence_ids=(candidate_evidence.evidence_id,),
            ),
        )

    older = append(
        "temporal-admission-older",
        "status",
        "r1",
        current_time - timedelta(days=10),
    )
    with pytest.raises(GroundingAdmissionError) as temporal_error:
        bind(older, "temporal-admission-older")
    assert temporal_error.value.code == "object_state_temporal_regression"

    stale = append(
        "temporal-admission-stale",
        "status",
        "r1",
        current_time + timedelta(days=1),
        attributes=(("quality.stale_replica", "true"),),
    )
    with pytest.raises(GroundingAdmissionError) as stale_error:
        bind(stale, "temporal-admission-stale")
    assert stale_error.value.code == "object_state_stale_basis"

    correction = append(
        "temporal-admission-current",
        "status",
        "r2",
        current_time - timedelta(days=20),
        predecessor="r1",
        attributes=(("quality.ambiguous_event_time", "true"),),
    )
    bind(correction, "temporal-admission-correction")


def test_extend_revision_may_retain_a_person_only_from_predecessor_support(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    atlas = register_object(object_registry, tenant, "Atlas", "extend-authority-atlas")
    elena = register_object(
        object_registry,
        tenant,
        "Elena Park",
        "extend-authority-elena",
        kind=ObjectKind.PERSON,
    )
    old = commit_evidence(
        evidence_ledger,
        tenant,
        "extend-authority-old",
        "Elena Park reported that Atlas is blocked on legal review.",
    )
    current_evidence = commit_evidence(
        evidence_ledger,
        tenant,
        "extend-authority-current",
        "Atlas remains blocked on security review.",
    )
    current_entry = ObjectLocalStateEntryRecord(
        handle=ObjectLocalStateEntryHandle(token="atlas-status"),
        entry_id="atlas-status",
        entry_version=1,
        entry_version_id="atlas-status-v1",
        dimension="execution status",
        statement="Elena Park reports that Atlas is blocked on legal review.",
        basis_evidence_ids=(old.evidence_id,),
        grounded_object_ids=(atlas.object_id, elena.object_id),
        support_evidence_ids=(old.evidence_id,),
        support_grounded_object_ids=(atlas.object_id, elena.object_id),
        entry_version_digest="7" * 64,
        created_at=datetime(2026, 8, 20, tzinfo=UTC),
    )
    current_state = ObjectLocalStateRecord.model_construct(
        object_id=atlas.object_id,
        object_version=atlas.object_version,
        state_version=1,
        state_contract_version=2,
        summary=current_entry.statement,
        supporting_evidence_ids=(old.evidence_id,),
        active_entry_version_ids=(current_entry.entry_version_id,),
        active_entry_set_digest=object_local_state_active_entry_set_digest(
            (current_entry.entry_version_id,)
        ),
        active_entries=(current_entry,),
        formation_context=None,
        formation_context_digest=None,
        effect_digest="8" * 64,
        created_at=datetime(2026, 8, 20, tzinfo=UTC),
    )
    context = _context(
        tenant,
        object_registry,
        "extend-authority",
        evidence=(("current", current_evidence),),
        objects=(("atlas", atlas.object_id), ("elena", elena.object_id)),
        bound_objects_by_evidence_token={"current": (atlas.object_id,)},
        trigger_evidence_token="current",
    )
    snapshot = ObjectLocalStateSnapshot(
        access_scope_digest="0" * 64,
        targets=(
            ObjectLocalStateTarget(
                object_id=atlas.object_id,
                object_version=atlas.object_version,
                current=current_state,
            ),
        ),
    )
    formation = ObjectLocalStateFormationContext(
        turn_request_digest="9" * 64,
        model_evidence_ids=(current_evidence.evidence_id,),
        trigger_evidence_ids=(current_evidence.evidence_id,),
    )
    admission = TrustedAdmission(evidence_ledger, object_registry)
    language = (
        "Elena Park reports that Atlas remains blocked on legal review, and Atlas is also "
        "blocked on security review."
    )

    effect = admission.bind_object_states(
        (
            UpdateObjectStateCall(
                object=_object_handle("atlas"),
                revise=(
                    StateEntryRevision(
                        entry=current_entry.handle,
                        support_mode=ObjectLocalStateRevisionSupportMode.EXTEND,
                        statement=language,
                        basis_evidence_handles=(_evidence_handle("current"),),
                    ),
                ),
            ),
        ),
        context,
        snapshot,
        formation,
    )[0]

    assert effect.entry_mutations[0].support_mode == (ObjectLocalStateRevisionSupportMode.EXTEND)
    assert elena.object_id in effect.entry_mutations[0].grounded_object_ids

    with pytest.raises(GroundingAdmissionError) as rejected:
        admission.bind_object_states(
            (
                UpdateObjectStateCall(
                    object=_object_handle("atlas"),
                    revise=(
                        StateEntryRevision(
                            entry=current_entry.handle,
                            support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                            statement=language,
                            basis_evidence_handles=(_evidence_handle("current"),),
                        ),
                    ),
                ),
            ),
            context,
            snapshot,
            formation,
        )
    assert rejected.value.code == "object_state_revision_requires_extend"
    assert rejected.value.spans == ("elena",)


@pytest.mark.parametrize("write_scope", ["direct", "affected_existing", "referenced_close_only"])
def test_state_closure_effect_aggregates_every_mutation_grounded_object(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    write_scope: str,
) -> None:
    atlas = register_object(object_registry, tenant, "Atlas", f"closure-grounding-{write_scope}")
    nimbus = register_object(
        object_registry,
        tenant,
        "Nimbus",
        f"closure-grounding-nimbus-{write_scope}",
    )
    old = commit_evidence(
        evidence_ledger,
        tenant,
        f"closure-grounding-old-{write_scope}",
        "Atlas has an active review involving Nimbus.",
    )
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        f"closure-grounding-trigger-{write_scope}",
        "The completed review is archived and no longer active.",
    )
    now = datetime(2026, 8, 29, tzinfo=UTC)
    entry = ObjectLocalStateEntryRecord(
        handle=ObjectLocalStateEntryHandle(token="atlas-review"),
        entry_id="atlas-review",
        entry_version=1,
        entry_version_id="atlas-review-v1",
        dimension="review status",
        statement="Atlas has an active review involving Nimbus.",
        basis_evidence_ids=(old.evidence_id,),
        grounded_object_ids=(atlas.object_id, nimbus.object_id),
        support_evidence_ids=(old.evidence_id,),
        support_grounded_object_ids=(atlas.object_id, nimbus.object_id),
        entry_version_digest="a" * 64,
        created_at=now,
    )
    current = ObjectLocalStateRecord.model_construct(
        object_id=atlas.object_id,
        object_version=atlas.object_version,
        state_version=1,
        state_contract_version=2,
        summary=entry.statement,
        supporting_evidence_ids=(old.evidence_id,),
        active_entry_version_ids=(entry.entry_version_id,),
        active_entry_set_digest=object_local_state_active_entry_set_digest(
            (entry.entry_version_id,)
        ),
        active_entries=(entry,),
        formation_context=None,
        formation_context_digest=None,
        effect_digest="b" * 64,
        created_at=now,
    )
    trigger_objects = (nimbus.object_id,)
    context = _context(
        tenant,
        object_registry,
        f"closure-grounding-{write_scope}",
        evidence=(("trigger", trigger),),
        objects=(("atlas", atlas.object_id), ("nimbus", nimbus.object_id)),
        bound_objects_by_evidence_token={"trigger": trigger_objects},
        trigger_evidence_token="trigger",
    )
    effect = TrustedAdmission(evidence_ledger, object_registry).bind_object_states(
        (
            UpdateObjectStateCall(
                object=_object_handle("atlas"),
                close=(
                    StateEntryClosure(
                        entry=entry.handle,
                        disposition=ObjectLocalStateCloseDisposition.RESOLVED,
                        reason="The completed review is archived and no longer active.",
                        basis_evidence_handles=(_evidence_handle("trigger"),),
                    ),
                ),
            ),
        ),
        context,
        ObjectLocalStateSnapshot(
            access_scope_digest="0" * 64,
            targets=(
                ObjectLocalStateTarget(
                    object_id=atlas.object_id,
                    object_version=atlas.object_version,
                    write_scope=write_scope,
                    current=current,
                ),
            ),
        ),
        ObjectLocalStateFormationContext(
            turn_request_digest="c" * 64,
            model_evidence_ids=(trigger.evidence_id,),
            trigger_evidence_ids=(trigger.evidence_id,),
        ),
    )[0]

    mutation_grounded = {
        effect.object_id,
        *(
            object_id
            for mutation in effect.entry_mutations
            for object_id in mutation.grounded_object_ids
        ),
    }
    assert set(effect.grounded_object_ids) == mutation_grounded
    assert nimbus.object_id in effect.grounded_object_ids


@pytest.mark.parametrize("write_scope", ["direct", "affected_existing"])
def test_affected_state_can_revise_and_add_without_direct_owner_binding(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    write_scope: str,
) -> None:
    security = register_object(
        object_registry,
        tenant,
        "Security Team",
        "affected-revise-security",
        kind=ObjectKind.ORGANIZATION,
    )
    atlas = register_object(object_registry, tenant, "Atlas", "affected-revise-atlas")
    nimbus = register_object(object_registry, tenant, "Nimbus", "affected-revise-nimbus")
    prior = commit_evidence(
        evidence_ledger,
        tenant,
        "affected-revise-prior",
        "Security Team reports Atlas rollout is blocked by pending Nimbus approval.",
    )
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        "affected-revise-trigger",
        "Nimbus approval is now conditional rather than pending.",
    )
    now = datetime(2026, 8, 31, tzinfo=UTC)
    entry = ObjectLocalStateEntryRecord(
        handle=ObjectLocalStateEntryHandle(token="security-atlas-blocker"),
        entry_id="security-atlas-blocker",
        entry_version=1,
        entry_version_id="security-atlas-blocker-v1",
        dimension="Nimbus approval dependency",
        statement="Security Team reports Atlas rollout is blocked by pending Nimbus approval.",
        basis_evidence_ids=(prior.evidence_id,),
        grounded_object_ids=(security.object_id, atlas.object_id, nimbus.object_id),
        support_evidence_ids=(prior.evidence_id,),
        support_grounded_object_ids=(security.object_id, atlas.object_id, nimbus.object_id),
        entry_version_digest="a" * 64,
        created_at=now,
    )
    current = ObjectLocalStateRecord.model_construct(
        object_id=security.object_id,
        object_version=security.object_version,
        state_version=1,
        state_contract_version=2,
        summary=entry.statement,
        supporting_evidence_ids=(prior.evidence_id,),
        active_entry_version_ids=(entry.entry_version_id,),
        active_entry_set_digest=object_local_state_active_entry_set_digest(
            (entry.entry_version_id,)
        ),
        active_entries=(entry,),
        formation_context=None,
        formation_context_digest=None,
        effect_digest="b" * 64,
        created_at=now,
    )
    context = _context(
        tenant,
        object_registry,
        "affected-revise",
        evidence=(("trigger", trigger),),
        objects=(
            ("security", security.object_id),
            ("atlas", atlas.object_id),
            ("nimbus", nimbus.object_id),
        ),
        bound_objects_by_evidence_token={"trigger": (nimbus.object_id,)},
        trigger_evidence_token="trigger",
    )
    snapshot = ObjectLocalStateSnapshot(
        access_scope_digest="0" * 64,
        targets=(
            ObjectLocalStateTarget(
                object_id=security.object_id,
                object_version=security.object_version,
                write_scope=write_scope,
                current=current,
            ),
        ),
    )
    formation = ObjectLocalStateFormationContext(
        turn_request_digest="c" * 64,
        model_evidence_ids=(trigger.evidence_id,),
        trigger_evidence_ids=(trigger.evidence_id,),
    )
    admission = TrustedAdmission(evidence_ledger, object_registry)

    effect = admission.bind_object_states(
        (
            UpdateObjectStateCall(
                object=_object_handle("security"),
                revise=(
                    StateEntryRevision(
                        entry=entry.handle,
                        support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                        statement=(
                            "Security Team reports Atlas rollout is conditionally blocked by "
                            "Nimbus approval."
                        ),
                        basis_evidence_handles=(_evidence_handle("trigger"),),
                    ),
                ),
            ),
        ),
        context,
        snapshot,
        formation,
    )[0]

    assert effect.entry_mutations[0].operation == "revise"
    assert effect.entry_mutations[0].entry_id == entry.entry_id
    assert nimbus.object_id in effect.entry_mutations[0].grounded_object_ids

    with nullcontext():
        admission.bind_object_states(
            (
                UpdateObjectStateCall(
                    object=_object_handle("security"),
                    add=(
                        StateEntryAdd(
                            dimension="new indirect belief",
                            statement="Security Team has a new indirect belief about Nimbus.",
                            basis_evidence_handles=(_evidence_handle("trigger"),),
                        ),
                    ),
                ),
            ),
            context,
            snapshot,
            formation,
        )

    unrelated_entry = entry.model_copy(
        update={
            "grounded_object_ids": (security.object_id, atlas.object_id),
            "support_grounded_object_ids": (security.object_id, atlas.object_id),
        }
    )
    unrelated_snapshot = snapshot.model_copy(
        update={
            "targets": (
                snapshot.targets[0].model_copy(
                    update={
                        "current": current.model_copy(update={"active_entries": (unrelated_entry,)})
                    }
                ),
            )
        }
    )
    unrelated_context = _context(
        tenant,
        object_registry,
        "unrelated-trigger-old-owner-basis",
        evidence=(("trigger", trigger), ("prior", prior)),
        objects=(
            ("security", security.object_id),
            ("atlas", atlas.object_id),
            ("nimbus", nimbus.object_id),
        ),
        bound_objects_by_evidence_token={
            "trigger": (nimbus.object_id,),
            "prior": (security.object_id,),
        },
        trigger_evidence_token="trigger",
    )
    with nullcontext():
        admission.bind_object_states(
            (
                UpdateObjectStateCall(
                    object=_object_handle("security"),
                    revise=(
                        StateEntryRevision(
                            entry=entry.handle,
                            support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                            statement=(
                                "Security Team reports Atlas rollout is "
                                "conditionally blocked "
                                "by Nimbus approval."
                            ),
                            basis_evidence_handles=(
                                _evidence_handle("trigger"),
                                _evidence_handle("prior"),
                            ),
                        ),
                    ),
                ),
            ),
            unrelated_context,
            unrelated_snapshot,
            formation.model_copy(
                update={
                    "model_evidence_ids": (trigger.evidence_id, prior.evidence_id),
                    "reconciliation_evidence_ids": (prior.evidence_id,),
                }
            ),
        )


def test_keep_only_review_does_not_require_mutation_trigger_grounding(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    atlas = register_object(object_registry, tenant, "Atlas", "keep-authority-atlas")
    nimbus = register_object(object_registry, tenant, "Nimbus", "keep-authority-nimbus")
    old = commit_evidence(
        evidence_ledger,
        tenant,
        "keep-authority-old",
        "Atlas remains in controlled operation.",
    )
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        "keep-authority-trigger",
        "Nimbus entered controlled operation.",
    )
    now = datetime(2026, 8, 31, tzinfo=UTC)
    entry = ObjectLocalStateEntryRecord(
        handle=ObjectLocalStateEntryHandle(token="atlas-operation"),
        entry_id="atlas-operation",
        entry_version=1,
        entry_version_id="atlas-operation-v1",
        dimension="operating mode",
        statement="Atlas remains in controlled operation.",
        basis_evidence_ids=(old.evidence_id,),
        grounded_object_ids=(atlas.object_id,),
        support_evidence_ids=(old.evidence_id,),
        support_grounded_object_ids=(atlas.object_id,),
        entry_version_digest="a" * 64,
        created_at=now,
    )
    current = ObjectLocalStateRecord.model_construct(
        object_id=atlas.object_id,
        object_version=atlas.object_version,
        state_version=1,
        state_contract_version=2,
        summary=entry.statement,
        supporting_evidence_ids=(old.evidence_id,),
        active_entry_version_ids=(entry.entry_version_id,),
        active_entry_set_digest=object_local_state_active_entry_set_digest(
            (entry.entry_version_id,)
        ),
        active_entries=(entry,),
        formation_context=None,
        formation_context_digest=None,
        effect_digest="b" * 64,
        created_at=now,
    )
    context = _context(
        tenant,
        object_registry,
        "keep-authority",
        evidence=(("trigger", trigger),),
        objects=(("atlas", atlas.object_id), ("nimbus", nimbus.object_id)),
        bound_objects_by_evidence_token={"trigger": (nimbus.object_id,)},
        trigger_evidence_token="trigger",
    )

    effects = TrustedAdmission(evidence_ledger, object_registry).bind_object_states(
        (
            UpdateObjectStateCall(
                object=_object_handle("atlas"),
                keep=(
                    StateEntryKeep(
                        entry=entry.handle,
                        reason="The Nimbus update does not change Atlas's operating mode.",
                    ),
                ),
            ),
        ),
        context,
        ObjectLocalStateSnapshot(
            access_scope_digest="0" * 64,
            targets=(
                ObjectLocalStateTarget(
                    object_id=atlas.object_id,
                    object_version=atlas.object_version,
                    write_scope="direct",
                    current=current,
                ),
            ),
        ),
        ObjectLocalStateFormationContext(
            turn_request_digest="c" * 64,
            model_evidence_ids=(trigger.evidence_id,),
            trigger_evidence_ids=(trigger.evidence_id,),
        ),
    )

    assert effects == ()


def test_normal_state_reads_synthesized_entry_but_only_adds_independent_observed_state(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    atlas = register_object(object_registry, tenant, "Atlas", "synthesized-read-atlas")
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        "synthesized-read-trigger",
        "Atlas now has a separately observed compliance review.",
    )
    context = _context(
        tenant,
        object_registry,
        "synthesized-read-run",
        evidence=(("trigger", trigger),),
        objects=(("atlas", atlas.object_id),),
        bound_objects_by_evidence_token={"trigger": (atlas.object_id,)},
        trigger_evidence_token="trigger",
    )
    synthesized = ObjectLocalStateEntryRecord(
        handle=ObjectLocalStateEntryHandle(token="learned-pattern"),
        entry_id="learned-pattern",
        entry_version=1,
        entry_version_id="learned-pattern-v1",
        dimension="release readiness pattern",
        statement="Atlas follows a learned release-readiness pattern.",
        basis_evidence_ids=(trigger.evidence_id,),
        grounded_object_ids=(atlas.object_id,),
        formation_mode="synthesized",
        basis_state_entry_version_ids=("basis-a-v1", "basis-b-v1"),
        learning_receipt_digest="3" * 64,
        entry_version_digest="4" * 64,
        created_at=datetime(2026, 8, 23, tzinfo=UTC),
    )
    current = ObjectLocalStateRecord.model_construct(
        object_id=atlas.object_id,
        object_version=atlas.object_version,
        state_version=1,
        state_contract_version=2,
        summary=synthesized.statement,
        supporting_evidence_ids=(trigger.evidence_id,),
        active_entry_version_ids=(synthesized.entry_version_id,),
        active_entry_set_digest=object_local_state_active_entry_set_digest(
            (synthesized.entry_version_id,)
        ),
        active_entries=(synthesized,),
        formation_context=None,
        formation_context_digest=None,
        effect_digest="5" * 64,
        created_at=datetime(2026, 8, 23, tzinfo=UTC),
    )
    snapshot = ObjectLocalStateSnapshot(
        access_scope_digest="0" * 64,
        targets=(
            ObjectLocalStateTarget(
                object_id=atlas.object_id,
                object_version=atlas.object_version,
                current=current,
            ),
        ),
    )
    formation = ObjectLocalStateFormationContext(
        turn_request_digest="6" * 64,
        model_evidence_ids=(trigger.evidence_id,),
        trigger_evidence_ids=(trigger.evidence_id,),
        governing_synthesized_entry_version_ids=(synthesized.entry_version_id,),
    )
    admission = TrustedAdmission(evidence_ledger, object_registry)

    with pytest.raises(ValueError, match="cannot revise a synthesized entry"):
        admission.bind_object_states(
            (
                UpdateObjectStateCall(
                    object=_object_handle("atlas"),
                    revise=(
                        StateEntryRevision(
                            entry=synthesized.handle,
                            support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                            statement="Atlas directly changed the learned pattern.",
                            basis_evidence_handles=(_evidence_handle("trigger"),),
                        ),
                    ),
                ),
            ),
            context,
            snapshot,
            formation,
        )
    with pytest.raises(ValueError, match="cannot close a synthesized entry"):
        admission.bind_object_states(
            (
                UpdateObjectStateCall(
                    object=_object_handle("atlas"),
                    close=(
                        StateEntryClosure(
                            entry=synthesized.handle,
                            disposition=ObjectLocalStateCloseDisposition.NO_LONGER_CURRENT,
                            reason="Atlas no longer follows the learned pattern.",
                            basis_evidence_handles=(_evidence_handle("trigger"),),
                        ),
                    ),
                ),
            ),
            context,
            snapshot,
            formation,
        )

    effect = admission.bind_object_states(
        (
            UpdateObjectStateCall(
                object=_object_handle("atlas"),
                add=(
                    StateEntryAdd(
                        dimension="compliance review status",
                        statement="Atlas has a separately observed compliance review.",
                        basis_evidence_handles=(_evidence_handle("trigger"),),
                    ),
                ),
            ),
        ),
        context,
        snapshot,
        formation,
    )[0]

    assert effect.active_entry_version_ids[0] == synthesized.entry_version_id
    assert len(effect.active_entry_version_ids) == 2
    assert effect.entry_mutations[0].formation_mode == "observed"


def test_observed_companyyear_six_action_response_admits_as_one_batch(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    payload = json.loads(_COMPANYYEAR_PRONOUN_FIXTURE.read_text())
    response = SemanticTurnResponse.model_validate_json(json.dumps(payload["response_json"]))
    assert response.finalization is not None
    evidence_tokens = (
        "h_52ea91b4273e7e7d0f0bc758",
        "h_69f49f821fa93f24ce5b1485",
        "h_f64249f956b43addb0060882",
        "h_7bdefc02f8279c15196f723e",
        "h_653a10bd89b2aa0ca1468ea4",
        "h_bc7b931e4ca3c505c50fd4bb",
        "h_f48eb3d8b1348b59aae70edc",
        "h_30624bc44888b60893d88704",
        "h_882f07a0c49f27fb71d18372",
        "h_e009a8dd7fee5b2c58d751bd",
    )
    names = (
        ("Avery Khan 333", ObjectKind.PERSON),
        ("Maya Khan 203", ObjectKind.PERSON),
        ("Theo Torres 081", ObjectKind.PERSON),
        ("Ravi Park 169", ObjectKind.PERSON),
        ("Sam Nguyen 036", ObjectKind.PERSON),
        ("Theo Chen 163", ObjectKind.PERSON),
        ("Sam Patel 240", ObjectKind.PERSON),
        ("Project CA6303", ObjectKind.PROJECT),
        ("Project 6C4D8A", ObjectKind.PROJECT),
        ("Project EADD6F", ObjectKind.PROJECT),
        ("Project 285691", ObjectKind.PROJECT),
        ("Project 9CDDC4", ObjectKind.PROJECT),
        ("Project 28ABA7", ObjectKind.PROJECT),
        ("Vendor 6D1A61", ObjectKind.ORGANIZATION),
        ("Backstage", ObjectKind.OTHER),
        ("Buildkite", ObjectKind.OTHER),
        ("Statuspage", ObjectKind.OTHER),
        ("Snyk", ObjectKind.OTHER),
    )
    registered = {
        name: register_object(
            object_registry,
            tenant,
            name,
            f"fixture-{ordinal}",
            kind=kind,
        )
        for ordinal, (name, kind) in enumerate(names, start=1)
    }
    evidence = tuple(
        (
            token,
            commit_evidence(
                evidence_ledger,
                tenant,
                f"fixture-evidence-{ordinal}",
                f"CompanyYear fixture Evidence {ordinal}.",
            ),
        )
        for ordinal, token in enumerate(evidence_tokens, start=1)
    )
    bound_names = (
        ("Avery Khan 333", "Project CA6303"),
        ("Maya Khan 203", "Project 6C4D8A"),
        ("Theo Torres 081", "Project EADD6F"),
        ("Ravi Park 169", "Project 285691"),
        ("Sam Nguyen 036", "Project 9CDDC4", "Vendor 6D1A61"),
        ("Project 9CDDC4", "Backstage"),
        ("Project 9CDDC4", "Buildkite"),
        ("Project 9CDDC4", "Statuspage"),
        ("Theo Chen 163", "Project 28ABA7"),
        ("Sam Patel 240", "Project 28ABA7", "Snyk"),
    )
    context = _context(
        tenant,
        object_registry,
        "companyyear-v6-pronoun-regression",
        evidence=evidence,
        objects=tuple(
            (f"object-{ordinal}", item.object_id)
            for ordinal, item in enumerate(registered.values(), start=1)
        ),
        bound_objects_by_evidence_token={
            token: tuple(registered[name].object_id for name in names_for_evidence)
            for token, names_for_evidence in zip(evidence_tokens, bound_names, strict=True)
        },
        trigger_evidence_tokens=evidence_tokens,
    )

    bound = TrustedAdmission(evidence_ledger, object_registry).bind(
        response.finalization.actions,
        context,
    )

    assert len(bound.batch.edits) == 6
    assert [len(item.basis_evidence_ids) for item in bound.batch.edits] == [1, 1, 1, 1, 4, 2]


def test_person_identity_requires_an_action_local_evidence_binding(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    maya = register_object(
        object_registry, tenant, "Maya Chen", "identity-maya", kind=ObjectKind.PERSON
    )
    atlas = register_object(object_registry, tenant, "Atlas", "identity-atlas")
    author_evidence = commit_evidence(
        evidence_ledger,
        tenant,
        "identity-author",
        "Maya Chen reported an update.",
    )
    project_evidence = commit_evidence(
        evidence_ledger,
        tenant,
        "identity-project",
        "Atlas is approved.",
    )
    context = _context(
        tenant,
        object_registry,
        "identity-firewall",
        evidence=(("author", author_evidence), ("project", project_evidence)),
        objects=(("maya", maya.object_id), ("atlas", atlas.object_id)),
        bound_objects_by_evidence_token={
            "author": (maya.object_id,),
            "project": (atlas.object_id,),
        },
    )
    admission = TrustedAdmission(evidence_ledger, object_registry)

    with pytest.raises(GroundingAdmissionError) as error:
        admission.bind(
            (RememberCall(statement="Maya Chen approved Atlas. ⟦project⟧"),),
            context,
        )
    assert error.value.code == "person_identity_not_authorized"
    assert error.value.spans == ("maya",)

    bound = admission.bind(
        (RememberCall(statement="Maya Chen reported Atlas approved. ⟦author⟧ ⟦project⟧"),),
        context,
    )
    assert isinstance(bound.batch.edits[0], Remember)
    assert frozenset(bound.batch.edits[0].object_ids) == {maya.object_id, atlas.object_id}

    project_only = admission.bind(
        (RememberCall(statement="Atlas is approved. ⟦project⟧"),),
        context,
    )
    assert isinstance(project_only.batch.edits[0], Remember)


def test_admission_context_rejects_evidence_authority_for_an_unissued_object(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    atlas = register_object(object_registry, tenant, "Atlas", "identity-closure-atlas")
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        "identity-closure-evidence",
        "Atlas is approved.",
    )

    with pytest.raises(ValueError, match="Evidence-bound Object IDs must be issued"):
        _context(
            tenant,
            object_registry,
            "identity-closure-run",
            evidence=(("e1", evidence),),
            objects=(("atlas", atlas.object_id),),
            bound_objects_by_evidence_token={"e1": (ObjectId("not-issued"),)},
        )


def test_admission_rejects_invented_inaccessible_and_spoofed_citations(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    atlas = register_object(object_registry, tenant, "Atlas", "atlas")
    restricted = commit_evidence(
        evidence_ledger,
        tenant,
        "restricted",
        "Atlas is approved.",
        compartments=frozenset({"legal"}),
    )
    context = _context(
        tenant,
        object_registry,
        "citation-run",
        evidence=(("e1", restricted),),
        objects=(("o1", atlas.object_id),),
    )
    admission = TrustedAdmission(evidence_ledger, object_registry)

    for statement, match in (
        ("Atlas is approved. ⟦invented⟧", "was not issued"),
        ("Atlas is approved. ⟦e1⟧", "inaccessible"),
    ):
        try:
            admission.bind((RememberCall(statement=statement),), context)
        except CitationAdmissionError as error:
            assert match in str(error)
        else:
            raise AssertionError("invalid citation unexpectedly passed admission")

    legal_context = context.model_copy(update={"principal": principal(tenant, "legal")})
    try:
        admission.bind(
            (RememberCall(statement=r"Source printed \⟦e999⟧; Atlas is approved. ⟦e1⟧"),),
            legal_context,
        )
    except CitationAdmissionError as error:
        assert "untrusted reserved" in str(error)
    else:
        raise AssertionError("escaped citation spoof unexpectedly passed admission")


def test_ambiguous_grounding_rejects_the_complete_buffer(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    project = register_object(object_registry, tenant, "Atlas Project", "project")
    system = register_object(
        object_registry, tenant, "Atlas System", "system", kind=ObjectKind.SYSTEM
    )
    for index, item in enumerate((project, system), start=1):
        object_registry.add_alias(
            AddAliasRequest(
                tenant_id=tenant,
                object_id=item.object_id,
                alias="Atlas",
            ),
            f"atlas-alias-{index}",
        )
    evidence = commit_evidence(evidence_ledger, tenant, "ambiguous", "Atlas is approved.")
    context = _context(
        tenant,
        object_registry,
        "ambiguous-run",
        evidence=(("e1", evidence),),
        objects=(("o1", project.object_id), ("o2", system.object_id)),
    )

    admission = TrustedAdmission(evidence_ledger, object_registry)
    try:
        admission.bind((RememberCall(statement="Atlas is approved. ⟦e1⟧"),), context)
    except GroundingAdmissionError as error:
        assert error.code == "ambiguous_object"
        assert error.spans == ("Atlas",)
    else:
        raise AssertionError("ambiguous Object grounding unexpectedly passed")


def test_authoritative_grounding_accepts_canonical_it_and_local_pronouns(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    information_technology = register_object(
        object_registry,
        tenant,
        "IT",
        "canonical-it",
        kind=ObjectKind.ORGANIZATION,
    )
    atlas = register_object(object_registry, tenant, "Atlas", "canonical-it-atlas")
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        "canonical-it-evidence",
        "IT approved Atlas.",
    )
    context = _context(
        tenant,
        object_registry,
        "canonical-it-run",
        evidence=(("e1", evidence),),
        objects=(("it", information_technology.object_id), ("atlas", atlas.object_id)),
    )
    admission = TrustedAdmission(evidence_ledger, object_registry)

    bound = admission.bind(
        (RememberCall(statement="IT approved Atlas. ⟦e1⟧"),),
        context,
    )

    edit = bound.batch.edits[0]
    assert isinstance(edit, Remember)
    assert edit.object_ids == tuple(
        sorted((information_technology.object_id, atlas.object_id), key=str)
    )

    target_handle = _proposition_handle("canonical-it-target")
    retirement_context = context.model_copy(
        update={
            "propositions": (
                IssuedProposition(
                    handle=target_handle,
                    proposition_id="canonical-it-target-id",
                    proposition_version=1,
                    meaning="Atlas approval is active.",
                    object_ids=(atlas.object_id,),
                    basis_evidence_ids=(evidence.evidence_id,),
                    is_current=True,
                ),
            ),
            "mutable_proposition_handles": (target_handle,),
            "corroboration_proposition_handles": (target_handle,),
        }
    )
    retirement = admission.bind(
        (
            RetireCall(
                target=target_handle,
                reason="IT withdrew Atlas approval. ⟦e1⟧",
            ),
        ),
        retirement_context,
    )
    assert isinstance(retirement.batch.edits[0], Retire)

    context_without_it = context.model_copy(update={"objects": (context.objects[1],)})
    local_reference = admission.bind(
        (RememberCall(statement="Atlas moved its launch date. ⟦e1⟧"),),
        context_without_it,
    )
    local_edit = local_reference.batch.edits[0]
    assert isinstance(local_edit, Remember)
    assert local_edit.object_ids == (atlas.object_id,)

    with pytest.raises(ReferenceAdmissionError) as captured:
        admission.bind(
            (RememberCall(statement="They approved Atlas. ⟦e1⟧"),),
            context_without_it,
        )
    assert captured.value.spans == ("They",)

    for statement, span in (
        ("Their approval covers Atlas. ⟦e1⟧", "Their"),
        ("The former approved Atlas. ⟦e1⟧", "former"),
    ):
        with pytest.raises(ReferenceAdmissionError) as unresolved_reference:
            admission.bind((RememberCall(statement=statement),), context_without_it)
        assert unresolved_reference.value.spans == (span,)

    with pytest.raises(ReferenceAdmissionError) as retirement_error:
        admission.bind(
            (
                RetireCall(
                    target=target_handle,
                    reason="They withdrew Atlas approval. ⟦e1⟧",
                ),
            ),
            retirement_context.model_copy(update={"objects": (context.objects[1],)}),
        )
    assert retirement_error.value.spans == ("They",)


def test_replace_regrounds_actor_and_binds_only_an_issued_target(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    maya = register_object(object_registry, tenant, "Maya Chen", "maya", kind=ObjectKind.PERSON)
    ravi = register_object(object_registry, tenant, "Ravi Shah", "ravi", kind=ObjectKind.PERSON)
    atlas = register_object(object_registry, tenant, "Atlas", "atlas")
    old_evidence = commit_evidence(evidence_ledger, tenant, "old", "Maya Chen owns Atlas.")
    new_evidence = commit_evidence(evidence_ledger, tenant, "new", "Ravi Shah owns Atlas.")
    admission = TrustedAdmission(evidence_ledger, object_registry)
    first_context = _context(
        tenant,
        object_registry,
        "first",
        evidence=(("e1", old_evidence),),
        objects=(("maya", maya.object_id), ("atlas", atlas.object_id)),
        bound_objects_by_evidence_token={"e1": (maya.object_id, atlas.object_id)},
    )
    first = admission.bind((RememberCall(statement="Maya Chen owns Atlas. ⟦e1⟧"),), first_context)
    first_commit = memory_ledger.apply(first.batch, first.context)
    target_id = first_commit.created_proposition_ids[0]
    target_handle = _proposition_handle("p1")
    replacement_context = _context(
        tenant,
        object_registry,
        "second",
        evidence=(("e2", new_evidence),),
        objects=(
            ("maya", maya.object_id),
            ("ravi", ravi.object_id),
            ("atlas", atlas.object_id),
        ),
        propositions=(
            IssuedProposition(
                handle=target_handle,
                proposition_id=target_id,
                proposition_version=1,
                meaning="Maya Chen owns Atlas.",
                object_ids=(maya.object_id, atlas.object_id),
                basis_evidence_ids=(old_evidence.evidence_id,),
                is_current=True,
            ),
        ),
        bound_objects_by_evidence_token={"e2": (ravi.object_id, atlas.object_id)},
    )
    bound = admission.bind(
        (ReplaceCall(target=target_handle, statement="Ravi Shah owns Atlas. ⟦e2⟧"),),
        replacement_context,
    )
    edit = bound.batch.edits[0]
    assert isinstance(edit, Replace)
    assert edit.object_ids == (ravi.object_id, atlas.object_id)
    assert maya.object_id not in edit.object_ids

    with pytest.raises(GroundingAdmissionError) as unauthorized:
        admission.bind(
            (ReplaceCall(target=target_handle, statement="Maya Chen owns Atlas. ⟦e2⟧"),),
            replacement_context,
        )
    assert unauthorized.value.code == "person_identity_not_authorized"
    assert unauthorized.value.spans == ("maya",)

    with pytest.raises(LifecycleAuthorityAdmissionError):
        admission.bind(
            (ReplaceCall(target=target_handle, statement="Ravi Shah owns Atlas. ⟦e2⟧"),),
            replacement_context.model_copy(
                update={
                    "mutable_proposition_handles": (),
                }
            ),
        )


def test_retirement_person_identity_requires_reason_evidence_authority(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    maya = register_object(
        object_registry,
        tenant,
        "Maya Chen",
        "retirement-identity-maya",
        kind=ObjectKind.PERSON,
    )
    atlas = register_object(object_registry, tenant, "Atlas", "retirement-identity-atlas")
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        "retirement-identity",
        "Atlas approval was withdrawn.",
    )
    target_handle = _proposition_handle("retirement-target")
    context = _context(
        tenant,
        object_registry,
        "retirement-identity-run",
        evidence=(("e1", evidence),),
        objects=(("maya", maya.object_id), ("atlas", atlas.object_id)),
        propositions=(
            IssuedProposition(
                handle=target_handle,
                proposition_id=PropositionId("retirement-identity-proposition"),
                proposition_version=1,
                meaning="Maya Chen approved Atlas.",
                object_ids=(maya.object_id, atlas.object_id),
                basis_evidence_ids=(evidence.evidence_id,),
                is_current=True,
            ),
        ),
        bound_objects_by_evidence_token={"e1": (atlas.object_id,)},
    )

    with pytest.raises(GroundingAdmissionError) as unauthorized:
        TrustedAdmission(evidence_ledger, object_registry).bind(
            (
                RetireCall(
                    target=target_handle,
                    reason="Maya Chen withdrew Atlas approval. ⟦e1⟧",
                ),
            ),
            context,
        )
    assert unauthorized.value.code == "person_identity_not_authorized"
    assert unauthorized.value.spans == ("maya",)


def test_remember_rejects_an_exact_issued_current_duplicate(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    atlas = register_object(object_registry, tenant, "Atlas", "duplicate-atlas")
    old = commit_evidence(evidence_ledger, tenant, "duplicate-old", "Atlas is approved.")
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        "duplicate-trigger",
        "Atlas is approved.",
    )
    target = _proposition_handle("duplicate-target")
    context = _context(
        tenant,
        object_registry,
        "duplicate-run",
        evidence=(("trigger", trigger),),
        objects=(("atlas", atlas.object_id),),
        propositions=(
            IssuedProposition(
                handle=target,
                proposition_id="duplicate-target-id",
                proposition_version=1,
                meaning="  ATLAS   is approved. ",
                object_ids=(atlas.object_id,),
                basis_evidence_ids=(old.evidence_id,),
                is_current=True,
            ),
        ),
        trigger_evidence_token="trigger",
        mutable_proposition_handles=(),
    )

    with pytest.raises(EquivalentCurrentPropositionAdmissionError) as captured:
        TrustedAdmission(evidence_ledger, object_registry).bind(
            (RememberCall(statement="Atlas is approved. ⟦trigger⟧"),),
            context,
        )

    assert captured.value.target_tokens == (target.token,)


def test_plural_same_as_requires_and_binds_explicit_trigger_evidence(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    atlas = register_object(object_registry, tenant, "Atlas", "plural-same-as-atlas")
    old = commit_evidence(evidence_ledger, tenant, "old-fact", "Atlas is approved.")
    first = commit_evidence(evidence_ledger, tenant, "first-confirmation", "Atlas is approved.")
    second = commit_evidence(
        evidence_ledger,
        tenant,
        "second-confirmation",
        "Atlas remains approved.",
    )
    target_handle = _proposition_handle("plural-target")
    first_handle = _evidence_handle("first-trigger")
    second_handle = _evidence_handle("second-trigger")
    context = _context(
        tenant,
        object_registry,
        "plural-same-as-run",
        evidence=(("first-trigger", first), ("second-trigger", second)),
        objects=(("atlas", atlas.object_id),),
        propositions=(
            IssuedProposition(
                handle=target_handle,
                proposition_id="plural-target-id",
                proposition_version=1,
                meaning="Atlas is approved.",
                object_ids=(atlas.object_id,),
                basis_evidence_ids=(old.evidence_id,),
                is_current=True,
            ),
        ),
        trigger_evidence_tokens=("first-trigger", "second-trigger"),
    )
    admission = TrustedAdmission(evidence_ledger, object_registry)

    with pytest.raises(HandleAdmissionError, match="explicit trigger Evidence"):
        admission.bind((SameAsCall(target=target_handle),), context)

    bound = admission.bind(
        (
            SameAsCall(
                target=target_handle,
                evidence_handles=(first_handle, second_handle),
            ),
        ),
        context,
    )

    edit = bound.batch.edits[0]
    assert isinstance(edit, Support)
    assert edit.corroborating_evidence_ids == (first.evidence_id, second.evidence_id)


def test_one_coherent_causal_statement_keeps_joint_basis_and_attribution(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    atlas = register_object(object_registry, tenant, "Atlas", "coherent-atlas")
    legal = register_object(
        object_registry, tenant, "Legal", "coherent-legal", kind=ObjectKind.ORGANIZATION
    )
    platform = register_object(
        object_registry, tenant, "Platform", "coherent-platform", kind=ObjectKind.SYSTEM
    )
    pending = commit_evidence(
        evidence_ledger, tenant, "pending", "Platform records approval as pending."
    )
    complete = commit_evidence(evidence_ledger, tenant, "complete", "Legal completed approval.")
    context = _context(
        tenant,
        object_registry,
        "coherent-run",
        evidence=(("e7", pending), ("e9", complete)),
        objects=(
            ("atlas", atlas.object_id),
            ("legal", legal.object_id),
            ("platform", platform.object_id),
        ),
    )
    statement = (
        "Atlas remains at launch risk because Platform still records Legal approval as pending, "
        "despite Legal having completed approval. ⟦e7⟧ ⟦e9⟧"
    )
    bound = TrustedAdmission(evidence_ledger, object_registry).bind(
        (RememberCall(statement=statement),), context
    )
    edit = bound.batch.edits[0]
    assert isinstance(edit, Remember)
    assert edit.meaning.startswith("Atlas remains at launch risk because Platform")
    assert edit.basis_evidence_ids == (pending.evidence_id, complete.evidence_id)
    assert set(edit.object_ids) == {atlas.object_id, legal.object_id, platform.object_id}


def test_independently_changing_meanings_remain_separate_edits(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    atlas = register_object(object_registry, tenant, "Atlas", "split-atlas")
    approval = commit_evidence(
        evidence_ledger,
        tenant,
        "split-approval",
        "Atlas legal approval is complete.",
    )
    staffing = commit_evidence(
        evidence_ledger,
        tenant,
        "split-staffing",
        "Atlas has two open engineering roles.",
    )
    context = _context(
        tenant,
        object_registry,
        "split-run",
        evidence=(("e1", approval), ("e2", staffing)),
        objects=(("atlas", atlas.object_id),),
    )
    bound = TrustedAdmission(evidence_ledger, object_registry).bind(
        (
            RememberCall(statement="Atlas legal approval is complete. ⟦e1⟧"),
            RememberCall(statement="Atlas has two open engineering roles. ⟦e2⟧"),
        ),
        context,
    )
    meanings = []
    for edit in bound.batch.edits:
        assert isinstance(edit, Remember)
        meanings.append(edit.meaning)
    assert tuple(meanings) == (
        "Atlas legal approval is complete.",
        "Atlas has two open engineering roles.",
    )


def test_commit_rejects_a_relevant_binding_corrected_after_admission(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    reference = SourceReferenceInput(
        source_instance_id=SourceInstanceId("jira"),
        namespace="project-id",
        value="ATLAS-1",
    )
    atlas = object_registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PROJECT,
            canonical_name="Atlas Project",
            source_reference=reference,
        ),
        "binding-drift-atlas",
    ).object
    other = register_object(object_registry, tenant, "Atlas System", "binding-drift-other")
    for index, item in enumerate((atlas, other), start=1):
        object_registry.add_alias(
            AddAliasRequest(tenant_id=tenant, object_id=item.object_id, alias="Atlas"),
            f"binding-drift-alias-{index}",
        )
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        "binding-drift",
        "Atlas is approved.",
    )
    mention = Mention(text="Atlas", start=0, end=5)
    bind_request = BindEvidenceRequest(
        tenant_id=tenant,
        evidence_id=evidence.evidence_id,
        mention=mention,
        resolver_version="exact-v1",
        principal=principal(tenant),
    )
    ambiguous = object_registry.bind(bind_request, "binding-drift-ambiguous").binding
    context = _context(
        tenant,
        object_registry,
        "binding-drift-run",
        evidence=(("e1", evidence),),
        objects=(("atlas", atlas.object_id),),
        current_binding_ids=(ambiguous.binding_id,),
    )
    bound = TrustedAdmission(evidence_ledger, object_registry).bind(
        (RememberCall(statement="Atlas is approved. ⟦e1⟧"),),
        context,
    )

    object_registry.bind(
        bind_request.model_copy(
            update={
                "source_reference": reference,
                "resolver_version": "source-ref-v1",
                "expected_current_binding_id": ambiguous.binding_id,
            }
        ),
        "binding-drift-corrected",
    )

    try:
        memory_ledger.apply(bound.batch, bound.context)
    except MemoryBindingDrift as error:
        assert "binding changed" in str(error)
    else:
        raise AssertionError("stale Evidence/Object binding unexpectedly committed")
    assert memory_ledger.current(tenant, principal(tenant)) == ()


def test_commit_rejects_object_registry_drift_after_grounding(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    atlas = register_object(object_registry, tenant, "Atlas", "object-drift-atlas")
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        "object-drift",
        "Atlas is approved.",
    )
    context = _context(
        tenant,
        object_registry,
        "object-drift-run",
        evidence=(("e1", evidence),),
        objects=(("atlas", atlas.object_id),),
    )
    bound = TrustedAdmission(evidence_ledger, object_registry).bind(
        (RememberCall(statement="Atlas is approved. ⟦e1⟧"),),
        context,
    )
    register_object(object_registry, tenant, "Beacon", "object-drift-beacon")

    try:
        memory_ledger.apply(bound.batch, bound.context)
    except MemoryObjectDrift as error:
        assert "Object Registry changed" in str(error)
    else:
        raise AssertionError("stale Object grounding unexpectedly committed")
    assert memory_ledger.current(tenant, principal(tenant)) == ()


def _bind_named_dimension_revision(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    *,
    slug: str,
    dimension: str,
    prior_content: str,
    current_content: str,
    revised_statement: str,
) -> tuple[ObjectLocalStateEffect, ...]:
    atlas = register_object(object_registry, tenant, "Atlas", f"{slug}-atlas")
    prior = commit_evidence(
        evidence_ledger,
        tenant,
        f"{slug}-prior",
        prior_content,
    )
    current_evidence = commit_evidence(
        evidence_ledger,
        tenant,
        f"{slug}-current",
        current_content,
    )
    entry = ObjectLocalStateEntryRecord(
        handle=ObjectLocalStateEntryHandle(token=f"{slug}-entry"),
        entry_id=f"{slug}-entry",
        entry_version=1,
        entry_version_id=f"{slug}-entry-v1",
        dimension=dimension,
        statement=prior_content,
        basis_evidence_ids=(prior.evidence_id,),
        grounded_object_ids=(atlas.object_id,),
        entry_version_digest="2" * 64,
        created_at=datetime(2026, 9, 1, tzinfo=UTC),
    )
    current = ObjectLocalStateRecord.model_construct(
        object_id=atlas.object_id,
        object_version=atlas.object_version,
        state_version=1,
        state_contract_version=2,
        summary=entry.statement,
        supporting_evidence_ids=(prior.evidence_id,),
        active_entry_version_ids=(entry.entry_version_id,),
        active_entry_set_digest=object_local_state_active_entry_set_digest(
            (entry.entry_version_id,)
        ),
        active_entries=(entry,),
        formation_context=None,
        formation_context_digest=None,
        effect_digest="3" * 64,
        created_at=datetime(2026, 9, 1, tzinfo=UTC),
    )
    return TrustedAdmission(evidence_ledger, object_registry).bind_object_states(
        (
            UpdateObjectStateCall(
                object=_object_handle("atlas"),
                revise=(
                    StateEntryRevision(
                        entry=entry.handle,
                        support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                        statement=revised_statement,
                        basis_evidence_handles=(_evidence_handle("current"),),
                    ),
                ),
            ),
        ),
        _context(
            tenant,
            object_registry,
            f"{slug}-run",
            evidence=(("current", current_evidence),),
            objects=(("atlas", atlas.object_id),),
            bound_objects_by_evidence_token={"current": (atlas.object_id,)},
            trigger_evidence_token="current",
        ),
        ObjectLocalStateSnapshot(
            access_scope_digest="0" * 64,
            targets=(
                ObjectLocalStateTarget(
                    object_id=atlas.object_id,
                    object_version=atlas.object_version,
                    current=current,
                ),
            ),
        ),
        ObjectLocalStateFormationContext(
            turn_request_digest="4" * 64,
            model_evidence_ids=(current_evidence.evidence_id,),
            trigger_evidence_ids=(current_evidence.evidence_id,),
        ),
    )


def _bind_named_dimension_add(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    *,
    slug: str,
    dimension: str,
    evidence_content: str,
    statement: str,
    signal_types: tuple[str | None, ...] = ("architecture_decisions.adr.decision",),
    epistemic_form: StateEntryEpistemicForm = StateEntryEpistemicForm.GOVERNING_FACT,
) -> tuple[ObjectLocalStateEffect, ...]:
    atlas = register_object(object_registry, tenant, "Atlas", f"{slug}-atlas")
    evidence = tuple(
        (
            f"evidence-{index}",
            _commit_native_evidence(
                evidence_ledger,
                tenant,
                source=f"{slug}-source-{index}",
                item=f"{slug}-evidence-{index}",
                content=evidence_content,
                signal_type=signal_type,
            ),
        )
        for index, signal_type in enumerate(signal_types)
    )
    return TrustedAdmission(evidence_ledger, object_registry).bind_object_states(
        (
            UpdateObjectStateCall(
                object=_object_handle("atlas"),
                add=(
                    StateEntryAdd(
                        epistemic_form=epistemic_form,
                        dimension=dimension,
                        statement=statement,
                        basis_evidence_handles=tuple(
                            _evidence_handle(token) for token, _ in evidence
                        ),
                    ),
                ),
            ),
        ),
        _context(
            tenant,
            object_registry,
            f"{slug}-run",
            evidence=evidence,
            objects=(("atlas", atlas.object_id),),
            bound_objects_by_evidence_token={token: (atlas.object_id,) for token, _ in evidence},
            trigger_evidence_tokens=tuple(token for token, _ in evidence),
        ),
        ObjectLocalStateSnapshot(
            access_scope_digest="0" * 64,
            targets=(
                ObjectLocalStateTarget(
                    object_id=atlas.object_id,
                    object_version=atlas.object_version,
                ),
            ),
        ),
        ObjectLocalStateFormationContext(
            turn_request_digest="4" * 64,
            model_evidence_ids=tuple(item.evidence_id for _, item in evidence),
            trigger_evidence_ids=tuple(item.evidence_id for _, item in evidence),
        ),
    )


@pytest.mark.parametrize(
    "signal_type",
    (
        "issue_tracker.issue.fields.description",
        "customer_success.call_to_action.comments",
        "team_chat.events_api.message.event.text",
    ),
)
def test_material_report_can_add_without_an_enacted_act(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    signal_type: str,
) -> None:
    statement = "Engineering reports Atlas delivery is blocked by its security review."
    effects = _bind_named_dimension_add(
        evidence_ledger,
        object_registry,
        tenant,
        slug="material-report",
        dimension="delivery security dependency",
        evidence_content=statement,
        statement=statement,
        signal_types=(signal_type,),
        epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
    )
    assert effects[0].entry_mutations[0].statement == "Attributed report: " + statement


def test_add_allows_native_fact_without_dimension_word_overlap(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    effects = _bind_named_dimension_add(
        evidence_ledger,
        object_registry,
        tenant,
        slug="add-named-dimension-explicit",
        dimension="release readiness",
        evidence_content="Atlas is approved to ship.",
        statement="Atlas is approved to ship.",
    )

    assert effects[0].entry_mutations[0].operation == "add"


def test_add_origin_allows_governed_fact_with_generic_dimension(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    effects = _bind_named_dimension_add(
        evidence_ledger,
        object_registry,
        tenant,
        slug="add-governed-generic-dimension",
        dimension="project status",
        evidence_content="Atlas is complete.",
        statement="Atlas is complete.",
    )
    assert effects[0].entry_mutations[0].operation == "add"


@pytest.mark.parametrize("signal_type", [None, "unknown.projection"])
def test_qualified_add_rejects_missing_and_unknown_types(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    signal_type: str | None,
) -> None:
    with pytest.raises(GroundingAdmissionError) as raised:
        _bind_named_dimension_add(
            evidence_ledger,
            object_registry,
            tenant,
            slug="add-origin-denied",
            dimension="release readiness",
            evidence_content="Atlas release readiness status is blocked.",
            statement="Atlas release readiness status is blocked.",
            signal_types=(signal_type,),
            epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
        )

    assert raised.value.code in {
        "object_state_signal_type_missing",
        "object_state_signal_type_unknown",
    }
    assert raised.value.spans == ()


def test_add_origin_allows_attributed_explicit_commitment(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    effects = _bind_named_dimension_add(
        evidence_ledger,
        object_registry,
        tenant,
        slug="add-commitment",
        dimension="delivery commitment",
        evidence_content="The Atlas team commits to shipping on Friday.",
        statement="The Atlas team committed to shipping on Friday.",
        signal_types=("team_chat.events_api.message.event.text",),
        epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
    )
    assert effects[0].entry_mutations[0].statement == (
        "Attributed report: The Atlas team committed to shipping on Friday."
    )


@pytest.mark.parametrize(
    "signal_types",
    [
        ("architecture_decisions.adr.decision", "issue_tracker.issue.fields.description"),
        ("issue_tracker.issue.fields.description", "architecture_decisions.adr.decision"),
    ],
)
def test_governing_add_respects_every_basis_items_ceiling(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    signal_types: tuple[str, ...],
) -> None:
    with pytest.raises(GroundingAdmissionError, match="object_state_epistemic_overclaim"):
        _bind_named_dimension_add(
            evidence_ledger,
            object_registry,
            tenant,
            slug="add-mixed-origin",
            dimension="release readiness",
            evidence_content="Atlas release readiness is approved.",
            statement="Atlas release readiness is approved.",
            signal_types=signal_types,
            epistemic_form=StateEntryEpistemicForm.GOVERNING_FACT,
        )


def test_revision_basis_explicitly_addresses_named_dimension(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    effects = _bind_named_dimension_revision(
        evidence_ledger,
        object_registry,
        tenant,
        slug="named-dimension-explicit",
        dimension="release readiness status",
        prior_content="Atlas release readiness is awaiting approval.",
        current_content="Atlas release readiness is approved.",
        revised_statement="Atlas release readiness is approved.",
    )

    assert effects[0].entry_mutations[0].operation == "revise"


@pytest.mark.parametrize(
    ("slug", "dimension", "prior", "evidence", "revision"),
    (
        (
            "cancel-rollout",
            "Launch schedule",
            "Atlas launches on October 10.",
            "Atlas's October 10 rollout is cancelled, with no replacement rollout scheduled.",
            "Atlas's October 10 rollout is cancelled, and no replacement rollout is scheduled.",
        ),
        (
            "shift-dependent",
            "Due date",
            "Atlas review is due October 8, before October 10 launch.",
            "Atlas launches October 20, 2026. Its review remains two calendar days before launch.",
            "Atlas review is due October 18, 2026, two days before the October 20 launch.",
        ),
    ),
)
def test_revision_admits_supported_change_without_dimension_word_overlap(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    slug: str,
    dimension: str,
    prior: str,
    evidence: str,
    revision: str,
) -> None:
    effects = _bind_named_dimension_revision(
        evidence_ledger,
        object_registry,
        tenant,
        slug=slug,
        dimension=dimension,
        prior_content=prior,
        current_content=evidence,
        revised_statement=revision,
    )
    mutation = effects[0].entry_mutations[0]
    assert mutation.operation == "revise"
    assert mutation.statement == revision
    assert effects[0].active_entry_version_ids == (mutation.entry_version_id,)


def test_revision_basis_leaves_broad_operational_dimension_revisable(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    effects = _bind_named_dimension_revision(
        evidence_ledger,
        object_registry,
        tenant,
        slug="broad-operational-dimension",
        dimension="project operational status",
        prior_content="Atlas is active.",
        current_content="Atlas needs follow-up.",
        revised_statement="Atlas needs follow-up.",
    )

    assert effects[0].entry_mutations[0].operation == "revise"


@pytest.mark.parametrize("supported", [False, True])
@pytest.mark.parametrize("fallback", [False, True])
def test_company_uncertainty_matches_candidate_sets_not_words(
    evidence_ledger,
    object_registry,
    tenant,
    supported,
    fallback,
):
    from fyralis.retrieval import ContextReference

    company = register_object(
        object_registry, tenant, "Company", "company", kind=ObjectKind.ORGANIZATION
    )
    books = [register_object(object_registry, tenant, name, name) for name in ("Kestrel", "Vector")]
    for book in books:
        object_registry.add_alias(
            AddAliasRequest(tenant_id=tenant, object_id=book.object_id, alias="handbook"),
            "alias-" + book.canonical_name,
        )
    evidence = commit_evidence(evidence_ledger, tenant, "uncertain", "The handbook needs updating.")
    context = _context(
        tenant,
        object_registry,
        "uncertain-state",
        evidence=(("e", evidence),),
        objects=(
            ("company", company.object_id),
            ("k", books[0].object_id),
            ("v", books[1].object_id),
        ),
        trigger_evidence_token="e",
    )
    reference = ContextReference(
        text="The handbook",
        start=0,
        end=12,
        resolution_kind=ResolutionKind.AMBIGUOUS,
        object_handles=(
            (_object_handle("k"), _object_handle("v")) if supported else (_object_handle("k"),)
        ),
    )
    context = context.model_copy(
        update={
            "company_state_owner_object_id": company.object_id if fallback else None,
            "evidence": (
                context.evidence[0].model_copy(update={"uncertain_references": (reference,)}),
            ),
        }
    )
    call = UpdateObjectStateCall(
        object=_object_handle("company"),
        add=(
            StateEntryAdd(
                dimension="pending update",
                statement="Company reports an unidentified handbook needs updating.",
                basis_evidence_handles=(_evidence_handle("e"),),
            ),
        ),
    )
    admission = TrustedAdmission(evidence_ledger, object_registry)
    args = (
        (call,),
        context,
        ObjectLocalStateSnapshot(
            access_scope_digest="0" * 64,
            targets=(
                ObjectLocalStateTarget(
                    object_id=company.object_id, object_version=company.object_version
                ),
            ),
        ),
        ObjectLocalStateFormationContext(
            turn_request_digest="1" * 64,
            model_evidence_ids=(evidence.evidence_id,),
            trigger_evidence_ids=(evidence.evidence_id,),
        ),
    )
    if supported:
        assert admission.bind_object_states(*args)
    else:
        with pytest.raises(GroundingAdmissionError) as error:
            admission.bind_object_states(*args)
        assert error.value.code == (
            "state_uncertainty_not_supported_by_basis" if fallback else "ambiguous_object"
        )
        from fyralis.semantic_loop.runtime import _admission_error_code

        assert _admission_error_code(error.value) == (
            "state_uncertainty_not_supported_by_basis[handbook]"
            if fallback
            else "ambiguous_object[handbook]"
        )
    investigation = InvestigateCall(
        focus_objects=(_object_handle("company"),),
        question="Does the handbook reference identify Kestrel or Vector?",
        materiality="Its update is required before the drill.",
        resolution_need="Obtain a clarification of the handbook reference.",
        seed_evidence_handles=(_evidence_handle("e"),),
    )
    effect = admission.bind_investigations((investigation,), context)[0]
    assert effect.focus_object_ids == (company.object_id,)
    assert effect.seed_evidence_ids == (evidence.evidence_id,)


@pytest.mark.parametrize("punctuation", [". ", "; ", "\n"])
def test_observed_state_grammar_does_not_invent_identity(
    evidence_ledger,
    object_registry,
    tenant,
    punctuation,
):
    effects = _bind_named_dimension_add(
        evidence_ledger,
        object_registry,
        tenant,
        slug="grammar-state",
        dimension="standup excerpt scope",
        evidence_content=(
            "Atlas standup excerpts are posted. "
            "They omit routine turns and are not attendance logs."
        ),
        statement="Atlas standup excerpts are posted"
        + punctuation
        + "They omit routine turns and are not attendance logs.",
        signal_types=("architecture_decisions.adr.decision",),
    )
    assert len(effects[0].grounded_object_ids) == 1
    assert "not attendance logs" in effects[0].entry_mutations[0].statement


@pytest.mark.parametrize("punctuation", [". ", "; ", "\n"])
@pytest.mark.parametrize("authorized", [False, True])
def test_observed_state_person_pronoun_keeps_explicit_name_authority(
    evidence_ledger,
    object_registry,
    tenant,
    punctuation,
    authorized,
):
    atlas = register_object(object_registry, tenant, "Atlas", "pronoun-project")
    alex = register_object(
        object_registry, tenant, "Alex Chen", "pronoun-person", kind=ObjectKind.PERSON
    )
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        "pronoun-source",
        "Alex Chen owns Atlas. His current work is its feed adapter.",
    )
    context = _context(
        tenant,
        object_registry,
        "person-pronoun",
        evidence=(("e", evidence),),
        objects=(("atlas", atlas.object_id), ("alex", alex.object_id)),
        trigger_evidence_token="e",
        bound_objects_by_evidence_token={
            "e": (atlas.object_id, alex.object_id) if authorized else (atlas.object_id,)
        },
    )
    call = UpdateObjectStateCall(
        object=_object_handle("atlas"),
        add=(
            StateEntryAdd(
                dimension="feed adapter ownership",
                statement="Alex Chen owns Atlas"
                + punctuation
                + "His current work is the feed adapter.",
                basis_evidence_handles=(_evidence_handle("e"),),
            ),
        ),
    )
    args = (
        (call,),
        context,
        ObjectLocalStateSnapshot(
            access_scope_digest="0" * 64,
            targets=(
                ObjectLocalStateTarget(
                    object_id=atlas.object_id, object_version=atlas.object_version
                ),
            ),
        ),
        ObjectLocalStateFormationContext(
            turn_request_digest="1" * 64,
            model_evidence_ids=(evidence.evidence_id,),
            trigger_evidence_ids=(evidence.evidence_id,),
        ),
    )
    admission = TrustedAdmission(evidence_ledger, object_registry)
    if authorized:
        effects = admission.bind_object_states(*args)
        assert set(effects[0].grounded_object_ids) == {atlas.object_id, alex.object_id}
    else:
        with pytest.raises(GroundingAdmissionError, match="person_identity_not_authorized"):
            admission.bind_object_states(*args)
