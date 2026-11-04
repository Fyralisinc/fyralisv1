"""Schema-014 history stays readable without admitting new unanchored identities."""

from datetime import timedelta
from types import SimpleNamespace

import pytest
from pydantic import TypeAdapter, ValidationError

from fyralis.foundation import TenantId
from fyralis.objects import IdentityService
from fyralis.objects.identity_context import IdentityContextReader
from fyralis.objects.postgres import BindingConflict
from fyralis.objects.types import (
    BindEvidenceRequest,
    BindingDisposition,
    BindingMutationResult,
    ContextualBindEvidenceRequest,
    ObjectCommandResult,
    ObjectEventKind,
    ResolutionKind,
)
from fyralis.workflows.reconcile import ReconciliationWorker
from scripts.upgrade_alpen_customer_storage import native_json_contract
from tests.support.objects_postgres_registry import _commit_evidence, _principal, _register


def test_historical_source_decision_read_correction_invalidation_and_replay(
    connection_factory, evidence_ledger, object_registry, tenant, instant, monkeypatch
):
    principal = _principal(tenant)
    obj = _register(object_registry, tenant, "Atlas", "atlas").object
    support = _commit_evidence(evidence_ledger, tenant, "Atlas is the selected project.", "support")
    evidence = _commit_evidence(evidence_ledger, tenant, "We will work on it.", "decision")
    trigger = _commit_evidence(evidence_ledger, tenant, "Atlas needs review.", "trigger")
    binding_id = "historical-source-decision"
    version = object_registry.object_registry_version(tenant)
    # Reproduce the already-supported historical SQL shape, not a new runtime producer.
    with connection_factory() as c:
        c.execute(
            "INSERT INTO objects.evidence_binding_decisions "
            "(tenant_id,binding_id,evidence_id,decision_key,subject,resolution_kind,"
            "resolver_version,binding_sequence,object_registry_version,created_at) "
            "VALUES (%s,%s,%s,'project','selected project','resolved','historical',1,%s,%s)",
            (tenant, binding_id, evidence.evidence_id, version, instant),
        )
        c.execute(
            "INSERT INTO objects.evidence_binding_objects VALUES (%s,%s,%s,0)",
            (tenant, binding_id, obj.object_id),
        )
        c.execute(
            "INSERT INTO objects.current_evidence_bindings "
            "(tenant_id,evidence_id,binding_id,updated_at,decision_key) "
            "VALUES (%s,%s,%s,%s,'project')",
            (tenant, evidence.evidence_id, binding_id, instant),
        )
        c.execute(
            "INSERT INTO objects.contextual_binding_support VALUES (%s,%s,%s)",
            (tenant, binding_id, [support.evidence_id]),
        )
        c.execute("INSERT INTO objects.binding_sequences VALUES (%s,1)", (tenant,))

    original = object_registry.get_binding(tenant, binding_id, principal)
    assert original and original.mention is None
    assert (original.decision_key, original.subject, original.object_ids) == (
        "project",
        "selected project",
        (obj.object_id,),
    )
    assert object_registry.get_binding(tenant, binding_id, _principal(TenantId("other"))) is None
    get = evidence_ledger.get
    with monkeypatch.context() as patch:
        patch.setattr(
            evidence_ledger,
            "get",
            lambda t, e, p: None if e == support.evidence_id else get(t, e, p),
        )
        assert object_registry.get_binding(tenant, binding_id, principal) is None
    assert object_registry.get_binding(tenant, binding_id, principal) == original
    context, _ = IdentityContextReader(connection_factory, evidence_ledger, object_registry).read(
        tenant,
        principal,
        trigger.evidence_id,
        (),
        trigger.evidence_sequence,
        candidate_ids=(obj.object_id,),
    )
    history = context.candidates[0].evidence
    prior = next(s for s in history if s.evidence_id == evidence.evidence_id)
    assert prior.text == evidence.candidate.content
    assert prior.prior_bindings[0].mention == "selected project"

    old_receipt = BindingMutationResult(
        binding=original,
        disposition=BindingDisposition.CREATED,
        binding_watermark=1,
    ).model_dump(mode="json")
    del old_receipt["binding"]["tenant_id"]
    normalized, patches = native_json_contract(
        TypeAdapter(ObjectCommandResult), old_receipt, tenant
    )
    assert patches == [{"path": ["binding", "tenant_id"], "operation": "add_tenant"}]
    assert normalized["binding"]["subject"] == original.subject
    assert normalized["binding"]["mention"] is None

    base = dict(
        tenant_id=tenant,
        evidence_id=evidence.evidence_id,
        mention=None,
        resolver_version="identity-invalidated-v1",
        principal=principal,
    )
    with pytest.raises(ValidationError):
        BindEvidenceRequest(**base)
    contextual = dict(
        **base,
        decision_key="project",
        subject="selected project",
        expected_current_binding_id=binding_id,
        selected_object_ids=(),
        support_evidence_ids=(evidence.evidence_id,),
        expected_registry_version=version,
    )
    for changes in (
        {"expected_current_binding_id": None},
        {"selected_object_ids": (obj.object_id,)},
    ):
        with pytest.raises(ValidationError, match="only explicit existing invalidation"):
            ContextualBindEvidenceRequest(**(contextual | changes))
    with pytest.raises(BindingConflict, match="preserve its current anchor"):
        object_registry.bind(
            ContextualBindEvidenceRequest(**(contextual | {"subject": "wrong"})), "invalidate-wrong"
        )

    class Forbidden:
        def identify(self, context):
            raise AssertionError("no model call for historical invalidation")

    service = IdentityService(connection_factory, evidence_ledger, object_registry, Forbidden())
    affected = service.invalidate_support(tenant, principal, support.evidence_id, "invalidate")
    assert affected == (str(evidence.evidence_id),)
    assert (
        service.invalidate_support(tenant, principal, support.evidence_id, "invalidate") == affected
    )
    previous = object_registry.get_binding(tenant, binding_id, principal)
    assert previous and previous.superseded_by_binding_id
    current = object_registry.get_binding(tenant, previous.superseded_by_binding_id, principal)
    assert current and current.mention is None and current.object_ids == ()
    assert (current.decision_key, current.subject) == (original.decision_key, original.subject)
    assert current.resolution_kind == ResolutionKind.UNRESOLVED
    assert object_registry.current_binding(ContextualBindEvidenceRequest(**contextual)) == current
    # The actual emitted correction can be classified without assuming a text position.
    events = object_registry.claim_outbox(
        tenant,
        "history-test",
        10,
        instant + timedelta(minutes=1),
        event_kinds=frozenset({ObjectEventKind.BINDING_CORRECTED}),
    )
    assert len(events) == 1
    seen = []
    selector = SimpleNamespace(for_binding_correction=lambda *args: seen.append(args) or ())
    worker = SimpleNamespace(_object_reader=object_registry, _impact_selector=selector)
    transition = ReconciliationWorker._object_transition(worker, events[0], principal)
    assert transition.subject_key == f"{tenant}|{evidence.evidence_id}|decision:project"
    assert transition.binding_id == current.binding_id and seen[0][1] == current
