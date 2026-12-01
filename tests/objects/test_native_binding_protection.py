"""Native spans retain source identity through contextual correction and replay."""

import pytest
from psycopg.types.json import Jsonb

from fyralis.foundation import PrincipalId, SourceInstanceId
from fyralis.objects import (
    AddSourceReferenceRequest,
    BindEvidenceRequest,
    BindingConflict,
    BindingDisposition,
    ContextualBindEvidenceRequest,
    EvidenceMentionMismatch,
    EvidenceNotAccessible,
    Mention,
    ObjectCommandConflict,
    ObjectKind,
    ResolutionKind,
    SourceReferenceInput,
)
from tests.support.objects_postgres_registry import _commit_evidence, _principal, _register


def _fixture(registry, ledger, tenant, *, compartments=frozenset()):
    reference = SourceReferenceInput(
        source_instance_id=SourceInstanceId("object-test-source"),
        namespace="slack.channel.id",
        value="C-MOSAIC",
    )
    channel = _register(
        registry,
        tenant,
        "Mosaic",
        "native-channel",
        reference=reference,
        kind=ObjectKind.OTHER,
    ).object
    system = _register(
        registry,
        tenant,
        "Mosaic",
        "semantic-system",
        kind=ObjectKind.SYSTEM,
    ).object
    evidence = _commit_evidence(
        ledger,
        tenant,
        "Channel: Mosaic\nMosaic is blocked.",
        "native-span",
        compartments=compartments,
    )
    principal = _principal(tenant, *compartments)
    start = evidence.candidate.content.index("Mosaic")
    request = BindEvidenceRequest(
        tenant_id=tenant,
        evidence_id=evidence.evidence_id,
        mention=Mention(text="Mosaic", start=start, end=start + 6),
        principal=principal,
        source_reference=reference,
        resolver_version="trial-channel-source-reference-v1",
    )
    result = registry.bind(request, "native-header")
    return reference, channel, system, evidence, request, result


def _contextual(registry, native_request, binding, selected, *, mention=None, principal=None):
    return ContextualBindEvidenceRequest(
        tenant_id=native_request.tenant_id,
        evidence_id=native_request.evidence_id,
        mention=mention or native_request.mention,
        resolver_version="context-model-v1",
        principal=principal or native_request.principal,
        expected_current_binding_id=binding.binding_id if binding else None,
        expected_registry_version=registry.object_registry_version(native_request.tenant_id),
        selected_object_ids=selected,
        support_evidence_ids=(native_request.evidence_id,),
    )


def test_native_header_feedback_corrected_body_preserves_header_and_replay(
    object_registry,
    evidence_ledger,
    tenant,
    connection_factory,
):
    _, channel, system, evidence, request, native = _fixture(
        object_registry,
        evidence_ledger,
        tenant,
    )
    wrong = _contextual(object_registry, request, native.binding, (system.object_id,))
    with pytest.raises(BindingConflict, match=r"body mention.*explicit source_reference"):
        object_registry.bind(wrong, "semantic-correction")
    start = evidence.candidate.content.rindex("Mosaic")
    corrected = _contextual(
        object_registry,
        request,
        None,
        (system.object_id,),
        mention=Mention(text="Mosaic", start=start, end=start + 6),
    )
    body = object_registry.bind(corrected, "semantic-correction")
    assert body.disposition == BindingDisposition.CREATED
    assert body.binding.object_ids == (system.object_id,)
    assert object_registry.current_binding(request) == native.binding
    assert native.binding.object_ids == (channel.object_id,)
    assert object_registry.bind(corrected, "semantic-correction") == body
    assert object_registry.bind(request, "native-header") == native
    with pytest.raises(ObjectCommandConflict):
        object_registry.bind(wrong, "semantic-correction")
    with connection_factory() as c:
        assert c.execute(
            "SELECT count(*) FROM objects.evidence_binding_decisions WHERE tenant_id=%s",
            (tenant,),
        ).fetchone() == (2,)


def test_native_span_rejects_missing_reference_and_semantic_unbind(
    object_registry,
    evidence_ledger,
    tenant,
):
    _, _, _, _, request, native = _fixture(object_registry, evidence_ledger, tenant)
    exact = request.model_copy(
        update={
            "source_reference": None,
            "expected_current_binding_id": native.binding.binding_id,
            "resolver_version": "trial-channel-source-reference-v1",
        }
    )
    with pytest.raises(BindingConflict, match="native source identity"):
        object_registry.bind(exact, "exact-bypass")
    unbind = _contextual(object_registry, request, native.binding, ())
    with pytest.raises(BindingConflict, match="native source identity"):
        object_registry.bind(unbind, "semantic-not-entity")
    assert object_registry.binding_watermark(tenant) == native.binding.binding_sequence


def test_explicit_native_correction_requires_current_id_and_replays(
    object_registry,
    evidence_ledger,
    tenant,
):
    _, _, system, _, request, native = _fixture(object_registry, evidence_ledger, tenant)
    reference = SourceReferenceInput(
        source_instance_id=SourceInstanceId("object-test-source"),
        namespace="document.project.id",
        value="MOSAIC-SYSTEM",
    )
    object_registry.add_source_reference(
        AddSourceReferenceRequest(
            tenant_id=tenant,
            object_id=system.object_id,
            source_reference=reference,
        ),
        "system-reference",
    )
    correction = request.model_copy(
        update={
            "source_reference": reference,
            "resolver_version": "native-correction-v1",
        }
    )
    with pytest.raises(BindingConflict, match="must name the current"):
        object_registry.bind(correction, "native-correction")
    correction = correction.model_copy(
        update={
            "expected_current_binding_id": native.binding.binding_id,
        }
    )
    result = object_registry.bind(correction, "native-correction")
    assert result.disposition == BindingDisposition.CORRECTED
    assert result.binding.object_ids == (system.object_id,)
    assert result.binding.supersedes_binding_id == native.binding.binding_id
    assert object_registry.bind(correction, "native-correction") == result
    with pytest.raises(BindingConflict, match="must name the current"):
        object_registry.bind(
            request.model_copy(
                update={
                    "expected_current_binding_id": native.binding.binding_id,
                }
            ),
            "stale-native-correction",
        )


def test_historical_digest_proves_native_reference_for_a_different_principal(
    object_registry,
    evidence_ledger,
    tenant,
    connection_factory,
):
    _, _, system, _, request, native = _fixture(object_registry, evidence_ledger, tenant)
    with connection_factory() as c:
        # Reproduce pre-015 storage while preserving the original request digest.
        c.execute(
            "UPDATE objects.evidence_binding_decisions SET native_source_reference=NULL",
        )
        c.execute(
            "INSERT INTO objects.identity_runs "
            "(tenant_id,command_id,request_digest,request_json,status) "
            "VALUES (%s,'old-principal','saved',%s,'prepared')",
            (tenant, Jsonb({"request": {"principal": request.principal.model_dump(mode="json")}})),
        )
        before = c.execute(
            "SELECT request_digest,result_json FROM objects.object_command_receipts "
            "WHERE tenant_id=%s AND command_id='native-header'",
            (tenant,),
        ).fetchone()
    other = request.principal.model_copy(update={"principal_id": PrincipalId("later-model")})
    wrong = _contextual(
        object_registry,
        request,
        native.binding,
        (system.object_id,),
        principal=other,
    )
    with pytest.raises(BindingConflict, match="native source identity"):
        object_registry.bind(wrong, "historical-overwrite")
    assert object_registry.bind(request, "native-header") == native
    with connection_factory() as c:
        after = c.execute(
            "SELECT request_digest,result_json FROM objects.object_command_receipts "
            "WHERE tenant_id=%s AND command_id='native-header'",
            (tenant,),
        ).fetchone()
    assert after == before


def test_resolver_label_and_native_object_reference_do_not_prove_native_binding(
    object_registry,
    evidence_ledger,
    tenant,
    connection_factory,
):
    _, _, system, _, request, _ = _fixture(object_registry, evidence_ledger, tenant)
    start = request.mention.start + 7
    plain = request.model_copy(
        update={
            "source_reference": None,
            "mention": Mention(text="Mosaic", start=start, end=start + 6),
        }
    )
    initial = object_registry.bind(plain, "label-only")
    with connection_factory() as c:
        # The misleading native resolver label remains, but the original digest
        # proves only an exact-name request, not a source-reference request.
        assert c.execute(
            "SELECT native_source_reference FROM objects.evidence_binding_decisions "
            "WHERE binding_id=%s",
            (initial.binding.binding_id,),
        ).fetchone() == (None,)
    corrected = object_registry.bind(
        _contextual(object_registry, plain, initial.binding, (system.object_id,)),
        "plain-correction",
    )
    assert corrected.binding.object_ids == (system.object_id,)


def test_native_support_revocation_allows_invalidation_but_provenance_blocks_retarget(
    object_registry,
    evidence_ledger,
    tenant,
    connection_factory,
):
    reference, _, system, _, request, native = _fixture(object_registry, evidence_ledger, tenant)
    support = _commit_evidence(
        evidence_ledger,
        tenant,
        "Mosaic channel mapping",
        "restricted-native-support",
        compartments=frozenset({"identity-admin"}),
    )
    with connection_factory() as c:
        c.execute(
            "INSERT INTO objects.identity_reference_support "
            "SELECT tenant_id,source_reference_id,%s FROM objects.object_source_refs "
            "WHERE tenant_id=%s AND source_instance_id=%s AND reference_namespace=%s "
            "AND reference_value=%s",
            (
                [support.evidence_id],
                tenant,
                reference.source_instance_id,
                reference.namespace,
                reference.value,
            ),
        )
    invalidation = _contextual(object_registry, request, native.binding, ())
    result = object_registry.bind(invalidation, "support-invalidation")
    assert result.binding.resolution_kind == ResolutionKind.UNRESOLVED
    assert object_registry.bind(invalidation, "support-invalidation") == result
    with pytest.raises(BindingConflict, match="native source identity"):
        object_registry.bind(
            _contextual(object_registry, request, result.binding, (system.object_id,)),
            "retarget-empty",
        )
    admin = _principal(tenant, "identity-admin")
    restored_request = request.model_copy(
        update={
            "principal": admin,
            "expected_current_binding_id": result.binding.binding_id,
        }
    )
    restored = object_registry.bind(restored_request, "native-restoration")
    assert restored.binding.object_ids == native.binding.object_ids


def test_native_protection_keeps_evidence_tenant_span_and_replay_authority(
    object_registry,
    evidence_ledger,
    tenant,
):
    _, _, _, _, request, native = _fixture(
        object_registry,
        evidence_ledger,
        tenant,
        compartments=frozenset({"private"}),
    )
    denied = request.model_copy(update={"principal": _principal(tenant)})
    with pytest.raises(EvidenceNotAccessible):
        object_registry.bind(denied, "native-header")
    invalid = request.model_copy(update={"mention": Mention(text="Mosaic", start=0, end=6)})
    with pytest.raises(EvidenceMentionMismatch):
        object_registry.bind(invalid, "bad-native-span")
    assert object_registry.bind(request, "native-header") == native
