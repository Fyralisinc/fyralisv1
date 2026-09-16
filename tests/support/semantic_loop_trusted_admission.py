"""Shared scenario builders; contains no test cases."""

from fyralis.evidence import Evidence, EvidenceLedger, RevisionCapability
from fyralis.foundation import (
    HandleKind,
    ObjectId,
    RunHandle,
    RunId,
    TenantId,
)
from fyralis.objects import (
    ObjectRegistry,
)
from fyralis.semantic_loop import (
    AdmissionContext,
    IssuedEvidence,
    IssuedObject,
    IssuedProposition,
    StateEntryAdd,
    StateEntryEpistemicForm,
    TrustedAdmission,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateEffect,
    ObjectLocalStateFormationContext,
    ObjectLocalStateSnapshot,
    ObjectLocalStateTarget,
)
from tests.evidence.conftest import candidate as evidence_candidate
from tests.evidence.conftest import source_descriptor
from tests.memory.conftest import principal, register_object


def _evidence_handle(token: str) -> RunHandle:
    return RunHandle(kind=HandleKind.EVIDENCE, token=token)


def _object_handle(token: str) -> RunHandle:
    return RunHandle(kind=HandleKind.OBJECT, token=token)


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
