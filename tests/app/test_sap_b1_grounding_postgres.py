"""Native custody -> deterministic grounding -> separate authorization, never Think."""

from datetime import timedelta

import pytest

from fyralis.app.authorization import AuthorizationCoordinator
from fyralis.app.grounding import ExactGroundingWorker
from fyralis.app.sap_b1_grounding import (
    SAP_GROUNDING_POLICY,
    replan_unattempted_sap_b1_grounding_policy,
)
from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    PostgresAcquisitionState,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from fyralis.ingestion.sap_b1 import sap_compartments
from tests.support.sap_b1_native import NOW, canonical_fixture


def worker(connect, installation):
    return ExactGroundingWorker(
        connect,
        EvidenceLedger(connect),
        clock=FrozenClock(NOW),
        max_workers=1,
        tenant_id=installation.tenant_id,
        source_instance_id=installation.source_instance_id,
    )


def set_paused(connect, installation, paused):
    PostgresAcquisitionState(connect).set_paused(
        installation,
        paused=paused,
        operator_id="fabricated-owner",
        reason="explicit native pause/resume",
        now=NOW,
    )


def approve_items_live_resource(connect, installation):
    # Disabled resource rows are immutable. Approve the supported explicit lane identity.
    PostgresAcquisitionState(connect).register_resource(
        AcquisitionResourceV1(
            tenant_id=installation.tenant_id,
            source_instance_id=installation.source_instance_id,
            connector_installation_id=installation.connector_installation_id,
            installation_generation=installation.installation_generation,
            resource_id="Items:live",
            lane=AcquisitionLaneV1.LIVE,
        ),
        now=NOW,
    )


def replan(connect, installation, outcomes):
    return replan_unattempted_sap_b1_grounding_policy(
        connect,
        tenant_id=str(installation.tenant_id),
        source_instance_id=str(installation.source_instance_id),
        work_ids=tuple(o.grounding_work_id for o in outcomes),
        requested_by="fabricated-owner",
        reason="explicit approved collection correction",
        now=NOW,
    )


@pytest.mark.parametrize("historical", [False, True])
def test_native_resource_grounding_and_explicit_policy_correction(
    connection_factory, historical, monkeypatch
):
    if historical:
        # Reproduce original native issuance through its former capability policy.
        monkeypatch.setattr(
            "fyralis.app.sap_b1_ingestion_capability.SAP_GROUNDING_POLICY", "sap_b1-unconfigured-v1"
        )
    installations, outcomes, _ = canonical_fixture(
        connection_factory, resources=("Items", "BusinessPartners")
    )
    installation = installations[0]
    with connection_factory() as connection:
        policies = connection.execute(
            "SELECT source_grounding_policy_version FROM ingestion.grounding_readiness_work"
        ).fetchall()
        assert policies and all(
            row[0] == ("sap_b1-unconfigured-v1" if historical else SAP_GROUNDING_POLICY)
            for row in policies
        )
    if historical:
        assert set(replan(connection_factory, installation, outcomes)) == {
            o.grounding_work_id for o in outcomes
        }
        assert replan(connection_factory, installation, outcomes) == ()
    result = worker(connection_factory, installation).run_batch(
        worker_id="native-sap", limit=8, lease_until=NOW + timedelta(minutes=1)
    )
    assert result.claimed == result.completed_pending_authorization == 2
    assert result.quarantined == result.retryable_failure == result.identity_parked == 0
    assert replan(connection_factory, installation, outcomes) == ()
    with connection_factory() as connection:
        assert connection.execute("SELECT count(*) FROM objects.objects").fetchone()[0] == 2
        assert connection.execute("SELECT count(*) FROM ingestion.grounding_redrives").fetchone()[
            0
        ] == (2 if historical else 0)
        assert (
            connection.execute(
                "SELECT count(*) FROM evidence.route_outbox WHERE published_at IS NOT NULL"
            ).fetchone()[0]
            == 0
        )
    owner = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
    principal = PrincipalContext(
        tenant_id=installation.tenant_id,
        principal_id=PrincipalId("sap-reader"),
        compartments=sap_compartments(str(installation.source_instance_id)),
        policy_version=1,
    )
    for outcome in outcomes:
        authorized = owner.evaluate(
            tenant_id=installation.tenant_id,
            grounding_work_id=outcome.grounding_work_id,
            principal=principal,
        )
        assert authorized.decision == "READY_FOR_THINK"
        assert (
            EvidenceLedger(connection_factory).get(
                installation.tenant_id, outcome.evidence_id, principal
            )
            is not None
        )
    assert (
        worker(connection_factory, installation)
        .run_batch(worker_id="replay", limit=8, lease_until=NOW + timedelta(minutes=1))
        .claimed
        == 0
    )


@pytest.mark.parametrize("mutation", ["paused", "generation", "resource", "relationship"])
def test_native_grounding_denial_then_explicit_correction(connection_factory, mutation):
    installations, outcomes, _ = canonical_fixture(connection_factory)
    installation = installations[0]
    if mutation == "paused":
        set_paused(connection_factory, installation, True)
    with connection_factory() as connection:
        if mutation == "generation":
            connection.execute(
                "UPDATE connector_runtime.ingestion_installations SET installation_generation=2"
            )
        elif mutation == "resource":
            connection.execute("UPDATE connector_runtime.ingestion_resources SET enabled=false")
        elif mutation == "relationship":
            connection.execute(
                "UPDATE ingestion.grounding_readiness_work SET primary_object_claim=jsonb_set(primary_object_claim,'{relationship}','\"unrelated\"')"
            )
    result = worker(connection_factory, installation).run_batch(
        worker_id="denied", limit=1, lease_until=NOW + timedelta(minutes=1)
    )
    assert result.completed_pending_authorization == 0
    assert result.quarantined + result.retryable_failure == 1
    with connection_factory() as connection:
        assert connection.execute("SELECT count(*) FROM objects.objects").fetchone()[0] == 0
        if mutation == "generation":
            # Undo only the injected corruption; this is not successor-generation recovery.
            connection.execute(
                "UPDATE connector_runtime.ingestion_installations SET installation_generation=1"
            )
        elif mutation == "relationship":
            connection.execute(
                "UPDATE ingestion.grounding_readiness_work SET primary_object_claim=jsonb_set(primary_object_claim,'{relationship}','\"record_belongs_to_sap_b1_resource\"')"
            )
    if mutation == "paused":
        set_paused(connection_factory, installation, False)
    elif mutation == "resource":
        approve_items_live_resource(connection_factory, installation)
    owner = worker(connection_factory, installation)
    owner.redrive(
        tenant_id=installation.tenant_id,
        grounding_work_id=outcomes[0].grounding_work_id,
        requested_by="fabricated-owner",
        reason="corrected exact native scope",
    )
    assert (
        owner.run_batch(
            worker_id="corrected", limit=1, lease_until=NOW + timedelta(minutes=1)
        ).completed_pending_authorization
        == 1
    )


def test_existing_wrong_kind_source_identity_is_not_silently_replaced(connection_factory):
    from fyralis.ingestion.sap_b1 import SAP_REFERENCE_NAMESPACE, sap_source_prefix
    from fyralis.objects import (
        ObjectKind,
        ObjectRegistry,
        RegisterObjectRequest,
        SourceReferenceInput,
    )

    installations, _outcomes, _ = canonical_fixture(connection_factory)
    installation = installations[0]
    registry = ObjectRegistry(
        connection_factory, EvidenceLedger(connection_factory), clock=FrozenClock(NOW)
    )
    existing = registry.register(
        RegisterObjectRequest(
            tenant_id=installation.tenant_id,
            kind=ObjectKind.DOCUMENT,
            canonical_name="Fabricated conflicting catalog identity",
            source_reference=SourceReferenceInput(
                source_instance_id=installation.source_instance_id,
                namespace=SAP_REFERENCE_NAMESPACE,
                value=sap_source_prefix(str(installation.source_instance_id)) + "/Items",
            ),
        ),
        "fabricated-conflicting-public-registration",
    ).object
    result = worker(connection_factory, installation).run_batch(
        worker_id="wrong-kind", limit=1, lease_until=NOW + timedelta(minutes=1)
    )
    assert result.completed_pending_authorization == 0
    assert result.retryable_failure == 1
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT object_id,object_kind FROM objects.objects"
        ).fetchall() == [(str(existing.object_id), "document")]
        reason = connection.execute(
            "SELECT failure_reason FROM ingestion.grounding_attempts"
        ).fetchone()[0]
        assert "ObjectSourceIdentityConflict" in reason


@pytest.mark.parametrize("mutation", ["generation", "resource", "source"])
def test_original_unconfigured_replan_denial_and_same_work_correction(
    connection_factory, monkeypatch, mutation
):
    monkeypatch.setattr(
        "fyralis.app.sap_b1_ingestion_capability.SAP_GROUNDING_POLICY", "sap_b1-unconfigured-v1"
    )
    installations, outcomes, _ = canonical_fixture(connection_factory)
    installation = installations[0]
    with connection_factory() as connection:
        if mutation == "generation":
            connection.execute(
                "UPDATE connector_runtime.ingestion_installations SET installation_generation=2"
            )
        elif mutation == "resource":
            connection.execute("UPDATE connector_runtime.ingestion_resources SET enabled=false")
    if mutation == "source":
        with pytest.raises(ValueError, match="outside exact source"):
            replan_unattempted_sap_b1_grounding_policy(
                connection_factory,
                tenant_id=str(installation.tenant_id),
                source_instance_id="foreign-source",
                work_ids=(outcomes[0].grounding_work_id,),
                requested_by="fabricated-owner",
                reason="mistaken source scope",
                now=NOW,
            )
    else:
        with pytest.raises(PermissionError):
            replan(connection_factory, installation, outcomes)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT source_grounding_policy_version,attempt_number,current_state FROM ingestion.grounding_readiness_work"
        ).fetchall() == [("sap_b1-unconfigured-v1", 0, "PENDING_GROUNDING")]
        assert (
            connection.execute("SELECT count(*) FROM ingestion.grounding_redrives").fetchone()[0]
            == 0
        )
        if mutation == "generation":
            # Undo only the injected corruption; this is not successor-generation recovery.
            connection.execute(
                "UPDATE connector_runtime.ingestion_installations SET installation_generation=1"
            )
    if mutation == "resource":
        approve_items_live_resource(connection_factory, installation)
    assert replan(connection_factory, installation, outcomes) == (outcomes[0].grounding_work_id,)
    assert (
        worker(connection_factory, installation)
        .run_batch(worker_id="corrected-original", limit=1, lease_until=NOW + timedelta(minutes=1))
        .completed_pending_authorization
        == 1
    )


def test_fresh_pause_between_registration_and_finalization_denies_then_recovers(
    connection_factory, monkeypatch
):
    installations, outcomes, _ = canonical_fixture(connection_factory)
    installation = installations[0]
    owner = worker(connection_factory, installation)
    finalize = owner._finalize

    def pause_before_finalize(*args, **kwargs):
        if kwargs["decision"] == "GROUNDING_COMPLETE_PENDING_AUTHORIZATION":
            set_paused(connection_factory, installation, True)
        return finalize(*args, **kwargs)

    monkeypatch.setattr(owner, "_finalize", pause_before_finalize)
    result = owner.run_batch(
        worker_id="paused-after-register", limit=1, lease_until=NOW + timedelta(minutes=1)
    )
    assert result.completed_pending_authorization == 0
    assert result.retryable_failure == 1
    with connection_factory() as connection:
        assert connection.execute("SELECT count(*) FROM objects.objects").fetchone()[0] == 1
        assert (
            connection.execute(
                "SELECT count(*) FROM ingestion.grounding_reference_decisions"
            ).fetchone()[0]
            == 0
        )
        assert (
            connection.execute(
                "SELECT current_state FROM ingestion.grounding_readiness_work"
            ).fetchone()[0]
            == "RETRYABLE_FAILURE"
        )
    set_paused(connection_factory, installation, False)
    monkeypatch.setattr(owner, "_finalize", finalize)
    owner.redrive(
        tenant_id=installation.tenant_id,
        grounding_work_id=outcomes[0].grounding_work_id,
        requested_by="fabricated-owner",
        reason="restored current native approval",
    )
    assert (
        owner.run_batch(
            worker_id="corrected-finalize", limit=1, lease_until=NOW + timedelta(minutes=1)
        ).completed_pending_authorization
        == 1
    )
