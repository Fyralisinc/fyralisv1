import hashlib
import json

import pytest
from psycopg.types.json import Jsonb

from fyralis.app.authorization import (
    AuthorizationCoordinator,
    InstallationAuthorizationV1,
    ScopeAuthorizationV1,
)
from fyralis.foundation import FrozenClock
from fyralis.ingestion import IngestionCoordinator
from tests.ingestion.test_authorization_coordinator_postgres import (
    TENANT,
    _authorize_baseline,
    _principal,
    _ready_for_authorization,
)
from tests.ingestion.test_coordinator_postgres import (
    NOW,
    _authority,
    _delivery,
    _descriptor,
    _ledger,
    _recaptured_generation_wire,
)


@pytest.mark.parametrize("missing_identity", [None, "generation", "source", "connector", "type"])
def test_successor_requires_exact_verified_recapture_and_preserves_original_generation(
    connection_factory, missing_identity
):
    work = _ready_for_authorization(connection_factory)
    authorizer = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
    _authorize_baseline(authorizer)
    principal = _principal("jira.project:10001")
    assert (
        authorizer.evaluate(tenant_id=TENANT, grounding_work_id=work, principal=principal).decision
        == "READY_FOR_THINK"
    )
    authorizer.record_installation(
        InstallationAuthorizationV1(
            tenant_id=TENANT,
            source_instance_id="jira:synthetic",
            connector_installation_id="installation-synthetic",
            installation_generation=8,
            authority_version=2,
            active=True,
        )
    )
    assert (
        authorizer.evaluate(tenant_id=TENANT, grounding_work_id=work, principal=principal).decision
        == "ACCESS_PARKED"
    )
    authority = _authority()
    successor = authority.model_copy(
        update={
            "installation": authority.installation.model_copy(update={"installation_generation": 8})
        }
    )
    coordinator = IngestionCoordinator(
        connection_factory, _ledger(connection_factory), clock=lambda: NOW
    )
    receipt = coordinator.coordinate_jira_v1(
        _delivery(offset=6, payload=_recaptured_generation_wire(8)),
        authority=successor,
        active_descriptor=_descriptor(),
    )
    assert receipt.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    if missing_identity:
        field = {
            "generation": "installation_generation",
            "source": "source_instance_id",
            "connector": "connector_installation_id",
            "type": "source_type",
        }[missing_identity]
        # Fault injection into a disposable database, never a production writer.
        with connection_factory() as c:
            c.execute(
                "UPDATE ingestion.normalized_delivery_receipts "
                "SET validated_authority=validated_authority || %s WHERE offset_id=6",
                (Jsonb({field: 7 if field == "installation_generation" else "wrong"}),),
            )
    decision = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW)).evaluate(
        tenant_id=TENANT, grounding_work_id=work, principal=principal
    )
    assert decision.decision == ("ACCESS_PARKED" if missing_identity else "READY_FOR_THINK")
    if missing_identity:
        corrected = coordinator.coordinate_jira_v1(
            _delivery(offset=7, payload=_recaptured_generation_wire(8)),
            authority=successor,
            active_descriptor=_descriptor(),
        )
        assert corrected.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        assert (
            authorizer.evaluate(
                tenant_id=TENANT, grounding_work_id=work, principal=principal
            ).decision
            == "READY_FOR_THINK"
        )
    with connection_factory() as c:
        assert c.execute(
            "SELECT installation_generation FROM ingestion.grounding_readiness_work"
        ).fetchone() == (7,)
        assert c.execute("SELECT count(*) FROM evidence.items").fetchone() == (1,)


def test_legacy_receipt_replay_does_not_backfill_an_attestation(connection_factory):
    ledger = _ledger(connection_factory)
    ledger.register_source(_descriptor())
    coordinator = IngestionCoordinator(connection_factory, ledger, clock=lambda: NOW)
    coordinator.coordinate_jira_v1(
        _delivery(), authority=_authority(), active_descriptor=_descriptor()
    )

    with connection_factory() as c:
        c.execute("UPDATE ingestion.normalized_delivery_receipts SET validated_authority=NULL")
    replay = coordinator.coordinate_jira_v1(
        _delivery(), authority=_authority(), active_descriptor=_descriptor()
    )
    assert replay.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    with connection_factory() as c:
        assert c.execute(
            "SELECT validated_authority FROM ingestion.normalized_delivery_receipts"
        ).fetchone() == (None,)


def test_legacy_scope_digest_replays_without_inventing_generation_metadata(connection_factory):
    coordinator = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
    scope = ScopeAuthorizationV1(
        tenant_id=TENANT,
        source_instance_id="jira:synthetic",
        scope_kind="primary",
        reference_namespace="jira.project.id",
        reference_value="10001",
        authority_version=1,
        access_state="allowed",
        required_compartments=frozenset({"jira.project:10001"}),
    )
    coordinator.record_scope_access(scope)
    legacy = scope.model_dump(mode="json", exclude={"installation_generation"})
    legacy["required_compartments"] = sorted(scope.required_compartments)
    digest = hashlib.sha256(
        json.dumps(legacy, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()
    with connection_factory() as c:
        c.execute("UPDATE ingestion.scope_authorization_heads SET payload_digest=%s", (digest,))
        c.execute(
            "UPDATE ingestion.scope_authorization_transitions SET payload_digest=%s", (digest,)
        )
    coordinator.record_scope_access(scope)
    with connection_factory() as c:
        assert c.execute(
            "SELECT payload_digest,installation_generation FROM ingestion.scope_authorization_heads"
        ).fetchone() == (digest, None)
        assert c.execute(
            "SELECT count(*) FROM ingestion.scope_authorization_transitions"
        ).fetchone() == (1,)
