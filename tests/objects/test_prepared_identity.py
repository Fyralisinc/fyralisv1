"""Actual PostgreSQL identity checkpoint and proposal-retry boundaries."""

import pytest

from fyralis.objects import IdentityOutput, IdentityService, IdentityValidationError, ObjectRegistry
from tests.support.objects_identity_service import NewProject
from tests.support.objects_postgres_registry import _commit_evidence, _principal


def test_prepared_identity_is_call_free_rejects_bad_output_and_replays_acceptance(
    connection_factory, evidence_ledger, object_registry, tenant
):
    trigger = _commit_evidence(evidence_ledger, tenant, "Start Lantern.", "new")
    viewer = _principal(tenant)
    model = NewProject()
    service = IdentityService(connection_factory, evidence_ledger, object_registry, model)
    prepared = service.prepare(tenant, viewer, trigger.evidence_id, "shared")
    assert model.calls == 0
    assert prepared.result is None
    output = NewProject().identify(prepared.context)
    bad = output.model_copy(
        update={
            "proposals": (
                output.proposals[0].model_copy(
                    update={
                        "action": "match",
                        "targets": ("invented",),
                        "name": None,
                        "kind": None,
                        "local_id": None,
                    }
                ),
            )
        }
    )
    with pytest.raises(IdentityValidationError):
        service.apply_prepared(tenant, viewer, trigger.evidence_id, "shared", bad)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT output_json,status FROM objects.identity_runs WHERE command_id='shared'"
        ).fetchone() == (None, "prepared")
    first = service.apply_prepared(tenant, viewer, trigger.evidence_id, "shared", output)
    assert len(first.created_object_ids) == len(first.binding_ids) == 1
    assert service.apply_prepared(tenant, viewer, trigger.evidence_id, "shared", output) == first
    assert service.prepare(tenant, viewer, trigger.evidence_id, "shared").result == first
    checkpoint = service.checkpoint(tenant, viewer, "shared")
    assert checkpoint.object_before == checkpoint.binding_before == 0
    assert checkpoint.object_after > 0 and checkpoint.binding_after > 0
    with pytest.raises(IdentityValidationError, match="changed decisions"):
        service.apply_prepared(
            tenant, viewer, trigger.evidence_id, "shared", IdentityOutput(proposals=())
        )
    assert model.calls == 0


def test_prepared_acceptance_fault_rolls_back_output_checkpoint_and_object(
    connection_factory, evidence_ledger, tenant
):
    class Fault:
        enabled = True

        def hit(self, point):
            if self.enabled and point == "after_identity_commit_writes":
                self.enabled = False
                raise RuntimeError("lost connection")

    registry = ObjectRegistry(connection_factory, evidence_ledger, fault_injector=Fault())
    service = IdentityService(connection_factory, evidence_ledger, registry, NewProject())
    viewer = _principal(tenant)
    trigger = _commit_evidence(evidence_ledger, tenant, "Start Lantern.", "new")
    prepared = service.prepare(tenant, viewer, trigger.evidence_id, "shared")
    output = NewProject().identify(prepared.context)
    with pytest.raises(RuntimeError, match="lost connection"):
        service.apply_prepared(tenant, viewer, trigger.evidence_id, "shared", output)
    assert registry.object_registry_version(tenant) == 0
    with connection_factory() as connection:
        row = connection.execute(
            "SELECT output_json,request_json FROM objects.identity_runs WHERE command_id='shared'"
        ).fetchone()
    assert row[0] is None and "identity_checkpoint" not in row[1]
    assert service.apply_prepared(tenant, viewer, trigger.evidence_id, "shared", output).binding_ids


def test_prepared_search_extension_is_bounded_authorized_and_frozen_after_acceptance(
    connection_factory, evidence_ledger, object_registry, tenant
):
    earlier = _commit_evidence(
        evidence_ledger, tenant, "Lantern is a recovery project.", "register"
    )
    hidden = _commit_evidence(
        evidence_ledger, tenant, "Secret project.", "hidden", compartments=frozenset({"private"})
    )
    trigger = _commit_evidence(evidence_ledger, tenant, "Start Lantern.", "new")
    viewer = _principal(tenant)
    service = IdentityService(connection_factory, evidence_ledger, object_registry, NewProject())
    service.prepare(tenant, viewer, trigger.evidence_id, "shared")
    with pytest.raises(IdentityValidationError):
        service.extend_prepared_context(
            tenant, viewer, trigger.evidence_id, "shared", (hidden.evidence_id,)
        )
    context = service.extend_prepared_context(
        tenant, viewer, trigger.evidence_id, "shared", (earlier.evidence_id,)
    )
    assert earlier.evidence_id in {s.evidence_id for s in context.sources}
    output = NewProject().identify(context)
    service.apply_prepared(tenant, viewer, trigger.evidence_id, "shared", output)
    with pytest.raises(IdentityValidationError, match="already decided"):
        service.extend_prepared_context(tenant, viewer, trigger.evidence_id, "shared", ())
    other = trigger.evidence_id + "-wrong"
    with pytest.raises(IdentityValidationError, match="request changed"):
        service.apply_prepared(tenant, viewer, other, "shared", output)


def test_prepared_identity_cannot_absorb_unrelated_registry_changes(
    connection_factory, evidence_ledger, object_registry, tenant
):
    from fyralis.objects import ObjectKind, RegisterObjectRequest

    trigger = _commit_evidence(evidence_ledger, tenant, "Start Lantern.", "new")
    viewer = _principal(tenant)
    service = IdentityService(connection_factory, evidence_ledger, object_registry, NewProject())
    prepared = service.prepare(tenant, viewer, trigger.evidence_id, "shared")
    output = NewProject().identify(prepared.context)
    object_registry.register(
        RegisterObjectRequest(tenant_id=tenant, canonical_name="Other", kind=ObjectKind.PROJECT),
        "unrelated",
    )
    with pytest.raises(IdentityValidationError, match="registry changed"):
        service.apply_prepared(tenant, viewer, trigger.evidence_id, "shared", output)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT output_json,status FROM objects.identity_runs WHERE command_id='shared'"
        ).fetchone() == (None, "prepared")
    with pytest.raises(IdentityValidationError, match="not visible"):
        service.checkpoint(tenant, viewer, "shared")


def test_identity_acceptance_keeps_ingestion_route_held(
    connection_factory, evidence_ledger, object_registry, tenant
):
    seed = _commit_evidence(evidence_ledger, tenant, "Start Lantern.", "seed")
    appended = evidence_ledger.append_for_identity(
        seed.candidate.model_copy(update={"source_item_key": "held"}), "shared:evidence"
    )
    viewer = _principal(tenant)
    service = IdentityService(connection_factory, evidence_ledger, object_registry, NewProject())
    prepared = service.prepare(tenant, viewer, appended.evidence.evidence_id, "shared")
    service.apply_prepared(
        tenant,
        viewer,
        appended.evidence.evidence_id,
        "shared",
        NewProject().identify(prepared.context),
    )
    with connection_factory() as connection:
        rows = connection.execute(
            "SELECT identity_ready,status FROM evidence.route_outbox "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (tenant, appended.evidence.evidence_id),
        ).fetchall()
    assert rows and all(not ready and status == "pending" for ready, status in rows)
