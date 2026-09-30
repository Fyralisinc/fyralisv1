from datetime import timedelta
from time import monotonic

import psycopg

from fyralis.app.grounding import ExactGroundingWorker
from fyralis.evidence import EvidenceLedger, SemanticRoute
from fyralis.foundation import FrozenClock, TenantId
from fyralis.ingestion import (
    EvidenceSnapshotEnvelopeV1,
    IngestionCoordinator,
    NormalizedEnvelopeV1,
    derive_evidence_append_command_assertion_v1,
    deserialize_normalized_envelope,
    serialize_normalized_envelope_v1,
)
from fyralis.objects import (
    AddAliasRequest,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
    SourceReferenceInput,
)
from tests.ingestion.test_coordinator_postgres import (
    NORMALIZED,
    NOW,
    _authority,
    _delivery,
    _descriptor,
    _ledger,
)


def _catalog(
    connection_factory,
    *,
    primary: bool = True,
    actor: bool = False,
    duplicate_literal: bool = False,
) -> None:
    ledger = _ledger(connection_factory)
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(NOW))
    tenant_id = TenantId("tenant-synthetic")
    if primary:
        registry.register(
            RegisterObjectRequest(
                tenant_id=tenant_id,
                kind=ObjectKind.PROJECT,
                canonical_name="Safety Platform",
                source_reference=SourceReferenceInput(
                    source_instance_id=_descriptor().source_instance_id,
                    namespace="jira.project.id",
                    value="10001",
                ),
            ),
            "catalog-project-10001",
        )
    if actor:
        registry.register(
            RegisterObjectRequest(
                tenant_id=tenant_id,
                kind=ObjectKind.PERSON,
                canonical_name="Maya Example",
                source_reference=SourceReferenceInput(
                    source_instance_id=_descriptor().source_instance_id,
                    namespace="jira.user.account_id",
                    value="account-reporter",
                ),
            ),
            "catalog-person-account-reporter",
        )
    first = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant_id,
            kind=ObjectKind.SYSTEM,
            canonical_name="Café deployment",
        ),
        "catalog-system-cafe-deployment",
    ).object
    registry.add_alias(
        AddAliasRequest(tenant_id=tenant_id, object_id=first.object_id, alias="Café"),
        "catalog-alias-cafe-one",
    )
    if duplicate_literal:
        second = registry.register(
            RegisterObjectRequest(
                tenant_id=tenant_id,
                kind=ObjectKind.SYSTEM,
                canonical_name="Alternate deployment system",
            ),
            "catalog-system-cafe-migration",
        ).object
        registry.add_alias(
            AddAliasRequest(
                tenant_id=tenant_id, object_id=second.object_id, alias="Café deployment"
            ),
            "catalog-alias-cafe-two",
        )


def _wire_with_actor() -> bytes:
    envelope = deserialize_normalized_envelope(NORMALIZED.read_bytes())
    assert isinstance(envelope.root, EvidenceSnapshotEnvelopeV1)
    payload = envelope.root.payload.model_copy(
        update={"author_locator": "jira:user:account-reporter"}
    )
    assertion = derive_evidence_append_command_assertion_v1(
        _authority().installation,
        source_item_key=payload.source_item_key,
        revision_key=payload.revision_key,
    )
    return serialize_normalized_envelope_v1(
        NormalizedEnvelopeV1(
            root=envelope.root.model_copy(
                update={"payload": payload, "command_id_assertion": str(assertion.command_id)}
            )
        )
    )


def _wire_for_item(index: int) -> bytes:
    envelope = deserialize_normalized_envelope(NORMALIZED.read_bytes())
    assert isinstance(envelope.root, EvidenceSnapshotEnvelopeV1)
    payload = envelope.root.payload.model_copy(
        update={
            "source_item_key": f"load-{index}",
            "source_locator": f"jira:issue:load-{index}",
        }
    )
    assertion = derive_evidence_append_command_assertion_v1(
        _authority().installation,
        source_item_key=payload.source_item_key,
        revision_key=payload.revision_key,
    )
    return serialize_normalized_envelope_v1(
        NormalizedEnvelopeV1(
            root=envelope.root.model_copy(
                update={"payload": payload, "command_id_assertion": str(assertion.command_id)}
            )
        )
    )


def _seed_work(connection_factory, *, wire: bytes | None = None) -> str:
    ledger = _ledger(connection_factory)
    ledger.register_source(_descriptor())
    coordinator = IngestionCoordinator(connection_factory, ledger, clock=lambda: NOW)
    receipt = coordinator.coordinate_jira_v1(
        _delivery(payload=wire),
        authority=_authority(),
        active_descriptor=_descriptor(),
    )
    return receipt.grounding_work_id


def _worker(connection_factory) -> ExactGroundingWorker:
    return ExactGroundingWorker(
        connection_factory,
        EvidenceLedger(connection_factory, clock=FrozenClock(NOW)),
        clock=FrozenClock(NOW),
    )


def test_exact_primary_actor_and_literal_grounding_stops_before_authorization(
    postgres_database_url: str, connection_factory
) -> None:
    work_id = _seed_work(connection_factory, wire=_wire_with_actor())
    _catalog(connection_factory, actor=True)

    result = _worker(connection_factory).run_batch(
        worker_id="grounder-a", limit=10, lease_until=NOW + timedelta(minutes=1)
    )

    assert result.claimed == 1
    assert result.completed_pending_authorization == 1
    assert result.identity_parked == 0
    with psycopg.connect(postgres_database_url) as connection:
        work = connection.execute(
            "SELECT current_state FROM ingestion.grounding_readiness_work "
            "WHERE grounding_work_id = %s",
            (work_id,),
        ).fetchone()
        attempt = connection.execute(
            "SELECT decision, resolved_count, ambiguous_count, unresolved_count, "
            "no_candidate_count FROM ingestion.grounding_attempts"
        ).fetchone()
        references = connection.execute(
            "SELECT reference_role, resolution_kind, object_id "
            "FROM ingestion.grounding_reference_decisions ORDER BY reference_role"
        ).fetchall()
        literals = connection.execute(
            "SELECT mention_text, resolution_kind FROM ingestion.grounding_literal_decisions "
            "ORDER BY mention_start"
        ).fetchall()
        route = connection.execute(
            "SELECT current_decision FROM evidence.route_readiness"
        ).fetchone()
    assert work == ("GROUNDING_COMPLETE_PENDING_AUTHORIZATION",)
    assert attempt == ("GROUNDING_COMPLETE_PENDING_AUTHORIZATION", 3, 0, 0, 0)
    assert [(row[0], row[1]) for row in references] == [
        ("actor", "resolved"),
        ("primary", "resolved"),
    ]
    assert all(row[2] is not None for row in references)
    assert literals == [("Café deployment", "resolved")]
    assert route == (None,)
    assert (
        _ledger(connection_factory).claim_outbox(
            TenantId("tenant-synthetic"),
            "think-worker",
            1,
            NOW + timedelta(minutes=2),
            semantic_route=SemanticRoute.ASSIMILATE,
        )
        == ()
    )


def test_missing_required_primary_parks_but_retains_incidental_outcomes(
    postgres_database_url: str, connection_factory
) -> None:
    work_id = _seed_work(connection_factory, wire=_wire_with_actor())
    _catalog(connection_factory, primary=False, actor=False)

    result = _worker(connection_factory).run_batch(
        worker_id="grounder-a", limit=10, lease_until=NOW + timedelta(minutes=1)
    )

    assert result.identity_parked == 1
    with psycopg.connect(postgres_database_url) as connection:
        state = connection.execute(
            "SELECT current_state FROM ingestion.grounding_readiness_work "
            "WHERE grounding_work_id = %s",
            (work_id,),
        ).fetchone()
        decisions = connection.execute(
            "SELECT reference_role, resolution_kind FROM ingestion.grounding_reference_decisions "
            "ORDER BY reference_role"
        ).fetchall()
        route = connection.execute(
            "SELECT current_decision FROM evidence.route_readiness"
        ).fetchone()
    assert state == ("IDENTITY_PARKED",)
    assert decisions == [("actor", "unresolved"), ("primary", "unresolved")]
    assert route == (None,)


def test_duplicate_names_are_recorded_ambiguous_without_blocking_resolved_primary(
    postgres_database_url: str, connection_factory
) -> None:
    _seed_work(connection_factory)
    _catalog(connection_factory, duplicate_literal=True)

    result = _worker(connection_factory).run_batch(
        worker_id="grounder-a", limit=1, lease_until=NOW + timedelta(minutes=1)
    )

    assert result.completed_pending_authorization == 1
    with psycopg.connect(postgres_database_url) as connection:
        rows = connection.execute(
            "SELECT mention_text, resolution_kind, candidate_object_ids "
            "FROM ingestion.grounding_literal_decisions ORDER BY mention_start"
        ).fetchall()
    assert len(rows) == 1
    assert rows[0][0:2] == ("Café deployment", "ambiguous")
    assert len(rows[0][2]) == 2


def test_two_workers_claim_one_work_once(postgres_database_url: str, connection_factory) -> None:
    _seed_work(connection_factory)
    _catalog(connection_factory)
    first = _worker(connection_factory).claim_batch(
        worker_id="grounder-a", limit=1, lease_until=NOW + timedelta(minutes=1)
    )
    second = _worker(connection_factory).claim_batch(
        worker_id="grounder-b", limit=1, lease_until=NOW + timedelta(minutes=1)
    )

    assert len(first) == 1
    assert second == ()
    with psycopg.connect(postgres_database_url) as connection:
        row = connection.execute(
            "SELECT current_state, lease_owner, attempt_number "
            "FROM ingestion.grounding_readiness_work"
        ).fetchone()
    assert row == ("GROUNDING_IN_PROGRESS", "grounder-a", 1)


def test_expired_lease_is_fenced_and_resumed_as_a_new_attempt(
    postgres_database_url: str, connection_factory
) -> None:
    _seed_work(connection_factory)
    _catalog(connection_factory)
    first = _worker(connection_factory)
    first.claim_batch(worker_id="grounder-stale", limit=1, lease_until=NOW + timedelta(minutes=1))
    later = NOW + timedelta(minutes=2)
    resumed = ExactGroundingWorker(
        connection_factory,
        EvidenceLedger(connection_factory, clock=FrozenClock(later)),
        clock=FrozenClock(later),
    )

    result = resumed.run_batch(
        worker_id="grounder-resume", limit=1, lease_until=later + timedelta(minutes=1)
    )

    assert result.completed_pending_authorization == 1
    with psycopg.connect(postgres_database_url) as connection:
        attempts = connection.execute(
            "SELECT attempt_number, decision, completed_at IS NOT NULL "
            "FROM ingestion.grounding_attempts ORDER BY attempt_number"
        ).fetchall()
    assert attempts == [
        (1, None, False),
        (2, "GROUNDING_COMPLETE_PENDING_AUTHORIZATION", True),
    ]


def test_conflicting_captured_primary_reference_is_quarantined(
    postgres_database_url: str, connection_factory
) -> None:
    work_id = _seed_work(connection_factory)
    _catalog(connection_factory)
    with psycopg.connect(postgres_database_url) as connection, connection.transaction():
        connection.execute(
            "UPDATE ingestion.grounding_readiness_work "
            "SET captured_primary_reference = 'different-project'"
        )

    result = _worker(connection_factory).run_batch(
        worker_id="grounder-a", limit=1, lease_until=NOW + timedelta(minutes=1)
    )

    assert result.quarantined == 1
    with psycopg.connect(postgres_database_url) as connection:
        state = connection.execute(
            "SELECT current_state FROM ingestion.grounding_readiness_work "
            "WHERE grounding_work_id = %s",
            (work_id,),
        ).fetchone()
        reason = connection.execute(
            "SELECT failure_reason FROM ingestion.grounding_attempts"
        ).fetchone()
        references = connection.execute(
            "SELECT count(*) FROM ingestion.grounding_reference_decisions"
        ).fetchone()
    assert state == ("QUARANTINED",)
    assert "captured primary reference conflicts" in reason[0]
    assert references == (0,)


def test_operator_redrive_after_catalog_correction_creates_a_new_attempt(
    postgres_database_url: str, connection_factory
) -> None:
    work_id = _seed_work(connection_factory)
    _catalog(connection_factory, primary=False)
    worker = _worker(connection_factory)
    worker.run_batch(worker_id="grounder-a", limit=1, lease_until=NOW + timedelta(minutes=1))
    _catalog(connection_factory)

    worker.redrive(
        tenant_id=TenantId("tenant-synthetic"),
        grounding_work_id=work_id,
        requested_by="operator@example.test",
        reason="authoritative project catalog imported",
    )
    result = worker.run_batch(
        worker_id="grounder-b", limit=1, lease_until=NOW + timedelta(minutes=2)
    )

    assert result.completed_pending_authorization == 1
    with psycopg.connect(postgres_database_url) as connection:
        attempts = connection.execute(
            "SELECT attempt_number, decision FROM ingestion.grounding_attempts "
            "ORDER BY attempt_number"
        ).fetchall()
        redrive = connection.execute(
            "SELECT requested_by, reason FROM ingestion.grounding_redrives"
        ).fetchone()
    assert attempts == [
        (1, "IDENTITY_PARKED"),
        (2, "GROUNDING_COMPLETE_PENDING_AUTHORIZATION"),
    ]
    assert redrive == ("operator@example.test", "authoritative project catalog imported")


def test_empty_catalog_scan_is_an_explicit_no_candidate_pass(
    postgres_database_url: str, connection_factory
) -> None:
    _seed_work(connection_factory)
    _catalog(connection_factory)
    with psycopg.connect(postgres_database_url) as connection, connection.transaction():
        connection.execute("DELETE FROM objects.object_aliases")
        connection.execute(
            "UPDATE objects.objects SET canonical_name = 'Unmentioned Object', "
            "normalized_name = 'unmentioned object' WHERE object_kind <> 'project'"
        )

    _worker(connection_factory).run_batch(
        worker_id="grounder-a", limit=1, lease_until=NOW + timedelta(minutes=1)
    )

    with psycopg.connect(postgres_database_url) as connection:
        attempt = connection.execute(
            "SELECT no_candidate_count FROM ingestion.grounding_attempts"
        ).fetchone()
        literals = connection.execute(
            "SELECT count(*) FROM ingestion.grounding_literal_decisions"
        ).fetchone()
    assert attempt == (1,)
    assert literals == (0,)


def test_bounded_parallel_batches_drain_a_multi_item_backlog(
    postgres_database_url: str, connection_factory
) -> None:
    ledger = _ledger(connection_factory)
    ledger.register_source(_descriptor())
    coordinator = IngestionCoordinator(connection_factory, ledger, clock=lambda: NOW)
    for index in range(128):
        coordinator.coordinate_jira_v1(
            _delivery(offset=index, payload=_wire_for_item(index)),
            authority=_authority(),
            active_descriptor=_descriptor(),
        )
    _catalog(connection_factory)
    worker = ExactGroundingWorker(
        connection_factory,
        EvidenceLedger(connection_factory, clock=FrozenClock(NOW)),
        clock=FrozenClock(NOW),
        max_workers=8,
    )

    started = monotonic()
    results = tuple(
        worker.run_batch(
            worker_id=f"grounder-load-{batch}",
            limit=32,
            lease_until=NOW + timedelta(minutes=1),
        )
        for batch in range(4)
    )
    elapsed = monotonic() - started

    assert tuple(result.claimed for result in results) == (32, 32, 32, 32)
    assert all(result.completed_pending_authorization == 32 for result in results)
    assert elapsed < 30
    with psycopg.connect(postgres_database_url) as connection:
        states = connection.execute(
            "SELECT current_state, count(*) FROM ingestion.grounding_readiness_work "
            "GROUP BY current_state"
        ).fetchall()
        attempts = connection.execute(
            "SELECT count(*) FROM ingestion.grounding_attempts"
        ).fetchone()
    assert states == [("GROUNDING_COMPLETE_PENDING_AUTHORIZATION", 128)]
    assert attempts == (128,)
