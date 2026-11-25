"""The add producer preserves and freshly authorizes a host-issued identity dependency."""

from types import SimpleNamespace

import pytest

from fyralis.foundation import (
    EvidenceId,
    HandleKind,
    ObjectId,
    PrincipalContext,
    PrincipalId,
    RunHandle,
    RunId,
    TenantId,
)
from fyralis.objects import ObjectKind
from fyralis.semantic_loop import (
    AdmissionContext,
    IssuedEvidence,
    IssuedObject,
    StateEntryAdd,
    TrustedAdmission,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.errors import GroundingAdmissionError
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateFormationContext,
    ObjectLocalStateSnapshot,
    ObjectLocalStateTarget,
)


def test_add_carries_issued_mapping_proof_and_rejects_its_withdrawal():
    tenant, owner = TenantId("mapping-add"), ObjectId("atlas")
    source, proof = EvidenceId("source-message"), EvidenceId("source-roster")
    handle = RunHandle(kind=HandleKind.EVIDENCE, token="issued-message")
    target = RunHandle(kind=HandleKind.OBJECT, token="issued-atlas")
    principal = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("operator"),
        compartments=frozenset(),
        policy_version=1,
    )
    context = AdmissionContext(
        tenant_id=tenant,
        semantic_run_id=RunId("named-add"),
        principal=principal,
        object_registry_version=1,
        trigger_evidence_handles=(handle,),
        evidence=(
            IssuedEvidence(
                handle=handle,
                evidence_id=source,
                bound_object_ids=(owner,),
                identity_support_evidence_ids=(proof,),
            ),
        ),
        objects=(IssuedObject(handle=target, object_id=owner, kind=ObjectKind.PROJECT),),
    )
    snapshot = ObjectLocalStateSnapshot(
        access_scope_digest="0" * 64,
        targets=(ObjectLocalStateTarget(object_id=owner, object_version=1),),
    )
    formation = ObjectLocalStateFormationContext(
        turn_request_digest="1" * 64,
        model_evidence_ids=(source,),
        trigger_evidence_ids=(source,),
    )
    addition = UpdateObjectStateCall(
        object=target,
        add=(
            StateEntryAdd(
                dimension="delivery owner",
                statement="Casey owns Atlas delivery (<@U17>).",
                basis_evidence_handles=(handle,),
            ),
        ),
    )

    class Reader:
        hidden = False

        def get(self, _tenant, evidence_id, _principal):
            return None if evidence_id == proof and self.hidden else object()

    class Grounder:
        def object_registry_version(self, _tenant):
            return 1

        def ground(self, _tenant, _meaning, _candidates, **_kwargs):
            return SimpleNamespace(object_registry_version=1, resolutions=())

    reader = Reader()
    admission = TrustedAdmission(reader, Grounder())
    (effect,) = admission.bind_object_states((addition,), context, snapshot, formation)
    assert effect.entry_mutations[0].basis_evidence_ids == (source, proof)
    assert effect.supporting_evidence_ids == (source, proof)
    # This is an implicit dependency, not a fabricated extra model-visible citation.
    assert effect.formation_context.model_evidence_ids == (source,)
    reader.hidden = True
    with pytest.raises(GroundingAdmissionError, match="object_state_basis_unavailable"):
        admission.bind_object_states((addition,), context, snapshot, formation)
    reader.hidden = False
    assert admission.bind_object_states((addition,), context, snapshot, formation) == (effect,)
