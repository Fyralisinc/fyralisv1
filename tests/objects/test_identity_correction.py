import pytest

from fyralis.foundation import SourceInstanceId
from fyralis.objects import (
    AddSourceReferenceRequest,
    CorrectIdentityRequest,
    EvidenceNotAccessible,
    IdentityService,
    MergeObjectsRequest,
    ObjectKind,
    ObjectMergeConflict,
    SourceReferenceInput,
)
from tests.support.objects_identity_sequences import output
from tests.support.objects_postgres_registry import _commit_evidence, _principal


def test_correction_can_replace_a_wrong_kind_without_a_preexisting_target(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    from fyralis.objects import IdentitySupport

    class Initial:
        model_version = "injected-wrong-kind"

        def identify(self, ctx):
            return output(ctx, "Cedar", kind=ObjectKind.SYSTEM)

    service = IdentityService(connection_factory, evidence_ledger, object_registry, Initial())
    first = _commit_evidence(evidence_ledger, tenant, "Cedar's notebook has a bug.", "first")
    old = service.resolve(tenant, _principal(tenant), first.evidence_id, "first")
    proof = _commit_evidence(
        evidence_ledger,
        tenant,
        "Cedar means our customer Cedar Instruments; it is not a software system.",
        "proof",
    )
    args = dict(
        name="Cedar Instruments",
        kind=ObjectKind.ORGANIZATION,
        support=IdentitySupport(evidence_id=proof.evidence_id, quote=proof.candidate.content),
        reason="Operator confirms the identity and correct classification.",
    )
    corrected = service.correct_identity(
        tenant, _principal(tenant), old.created_object_ids[0], "repair", **args
    )
    assert (
        service.correct_identity(
            tenant, _principal(tenant), old.created_object_ids[0], "repair", **args
        )
        == corrected
    )
    assert corrected.representative.kind == ObjectKind.ORGANIZATION
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM objects.objects").fetchone()[0] == 2
        assert (
            c.execute("SELECT count(*) FROM objects.identity_definition_support").fetchone()[0] == 2
        )


def test_failed_supported_correction_rolls_back_new_representative(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    from fyralis.objects import IdentitySupport, RegisterObjectRequest

    # Administrator/native identities are outside the source-derived correction contract.
    native = object_registry.register(
        RegisterObjectRequest(tenant_id=tenant, canonical_name="Cedar", kind=ObjectKind.SYSTEM),
        "administrator",
    ).object
    proof = _commit_evidence(evidence_ledger, tenant, "Cedar means Cedar Instruments.", "proof")

    class NoModel:
        model_version = "operator-only"

        def identify(self, context):
            raise AssertionError("operator correction must not invoke a model")

    service = IdentityService(connection_factory, evidence_ledger, object_registry, NoModel())
    with pytest.raises(ObjectMergeConflict, match="source-derived"):
        service.correct_identity(
            tenant,
            _principal(tenant),
            native.object_id,
            "repair",
            name="Cedar Instruments",
            kind=ObjectKind.ORGANIZATION,
            support=IdentitySupport(evidence_id=proof.evidence_id, quote=proof.candidate.content),
            reason="A rejected correction must not leak a new Object.",
        )
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM objects.objects").fetchone()[0] == 1
        assert c.execute("SELECT count(*) FROM objects.object_merges").fetchone()[0] == 0


def pair(connection_factory, evidence_ledger, object_registry, tenant):
    class Create:
        model_version = "injected-initial-kind-error"
        name = "Cedar"
        kind = ObjectKind.SYSTEM

        def identify(self, context):
            return output(context, self.name, kind=self.kind)

    model = Create()
    service = IdentityService(connection_factory, evidence_ledger, object_registry, model)
    old = _commit_evidence(evidence_ledger, tenant, "Cedar's notebook reproduced the bug.", "early")
    wrong = service.resolve(tenant, _principal(tenant), old.evidence_id, "early-identity")
    model.name, model.kind = "Cedar Instruments", ObjectKind.ORGANIZATION
    later = _commit_evidence(evidence_ledger, tenant, "Customer: Cedar Instruments.", "later")
    right = service.resolve(tenant, _principal(tenant), later.evidence_id, "later-identity")
    return wrong, right


def test_supported_cross_kind_correction_preserves_history_replay_and_new_context(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    wrong, right = pair(connection_factory, evidence_ledger, object_registry, tenant)
    old_id, target_id = wrong.created_object_ids[0], right.created_object_ids[0]
    proof = _commit_evidence(
        evidence_ledger,
        tenant,
        "Cedar is our abbreviation for the customer Cedar Instruments, not a software system.",
        "correction",
    )
    version = object_registry.object_registry_version(tenant)
    plain = MergeObjectsRequest(
        tenant_id=tenant,
        source_object_id=old_id,
        target_object_id=target_id,
        expected_object_registry_version=version,
    )
    with pytest.raises(ObjectMergeConflict, match="same kind"):
        object_registry.merge(plain, "plain-merge")
    request = CorrectIdentityRequest(
        **plain.model_dump(),
        principal=_principal(tenant),
        evidence_id=proof.evidence_id,
        quote=proof.candidate.content,
        reason="Operator confirms the early system classification was mistaken.",
    )
    corrected = object_registry.merge(request, "supported-correction")
    assert object_registry.merge(request, "supported-correction") == corrected
    assert object_registry.get(tenant, old_id, _principal(tenant)).kind == ObjectKind.SYSTEM
    assert object_registry.representative(tenant, old_id, _principal(tenant)).object_id == target_id
    assert (
        object_registry.representative(tenant, old_id, _principal(tenant)).kind
        == ObjectKind.ORGANIZATION
    )
    old_binding = object_registry.get_binding(tenant, wrong.binding_ids[0], _principal(tenant))
    assert old_binding.object_ids == (old_id,)
    with connection_factory() as c:
        stored = c.execute("SELECT correction_support FROM objects.object_merges").fetchone()[0]
        assert stored["quote"] == proof.candidate.content
        assert (
            c.execute(
                "SELECT count(*) FROM objects.object_outbox WHERE event_kind='object_merged'"
            ).fetchone()[0]
            == 1
        )

    class Later:
        model_version = "after-correction"

        def identify(self, ctx):
            assert old_id not in {c.object_id for c in ctx.candidates}
            target = next(c for c in ctx.candidates if c.object_id == target_id)
            assert any(proof.candidate.content in s.text for s in target.evidence)
            return output(ctx, "Cedar", target=target_id)

    source = _commit_evidence(evidence_ledger, tenant, "Cedar accepted the patch.", "after")
    result = IdentityService(connection_factory, evidence_ledger, object_registry, Later()).resolve(
        tenant, _principal(tenant), source.evidence_id, "after-identity"
    )
    assert not result.created_object_ids
    assert object_registry.get_binding(
        tenant, result.binding_ids[0], _principal(tenant)
    ).object_ids == (target_id,)


@pytest.mark.parametrize("failure", ["private", "invented_quote", "native", "stale"])
def test_correction_preserves_authority_boundaries(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
    failure,
):
    wrong, right = pair(connection_factory, evidence_ledger, object_registry, tenant)
    old_id, target_id = wrong.created_object_ids[0], right.created_object_ids[0]
    if failure == "native":
        object_registry.add_source_reference(
            AddSourceReferenceRequest(
                tenant_id=tenant,
                object_id=old_id,
                source_reference=SourceReferenceInput(
                    source_instance_id=SourceInstanceId("source"),
                    namespace="native-system",
                    value="cedar-native-id",
                ),
            ),
            "native",
        )
    proof = _commit_evidence(
        evidence_ledger,
        tenant,
        "Cedar is Cedar Instruments.",
        "correction",
        compartments=frozenset({"private"}) if failure == "private" else frozenset(),
    )
    request = CorrectIdentityRequest(
        tenant_id=tenant,
        source_object_id=old_id,
        target_object_id=target_id,
        expected_object_registry_version=object_registry.object_registry_version(tenant)
        - int(failure == "stale"),
        principal=_principal(tenant, "private"),
        evidence_id=proof.evidence_id,
        quote="invented source" if failure == "invented_quote" else proof.candidate.content,
        reason="Operator correction under explicit source support.",
    )
    with pytest.raises((EvidenceNotAccessible, ObjectMergeConflict)):
        object_registry.merge(request, "rejected")
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM objects.object_merges").fetchone()[0] == 0
