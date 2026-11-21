from datetime import timedelta

import psycopg
import pytest

from fyralis.app.authorization import (
    AuthorizationCoordinator,
    InstallationAuthorizationV1,
    ScopeAuthorizationV1,
)
from fyralis.app.github_installation_authority import (
    GitHubAuthorityUnavailable,
    PostgresGitHubInstallationAuthorityStore,
    github_authority_digest_v1,
    trusted_github_authority_v1,
)
from fyralis.app.github_prethink import GitHubPreThinkWorker
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.connectors.github import GitHubCollectionV1, github_acquisition_installation_v1
from fyralis.connectors.runtime import PostgresAcquisitionState
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from fyralis.ingestion import (
    AuthorityAssertionV1,
    IngestionCoordinator,
    NormalizedDeliveryV1,
    derive_evidence_append_command_assertion_v1,
    deserialize_normalized_envelope,
    serialize_normalized_envelope_v1,
)
from tests.connectors.test_github_acquisition_runtime import authority
from tests.connectors.test_github_normalization_adapter import (
    NOW,
    descriptor,
    normalized,
    outcome,
    page,
    versions,
)
from tests.deployment.test_database_access_postgres import _disposable_database
from tests.ingestion.test_grounding_worker_postgres import _seed_work as seed_jira_work


def _setup(connect, tmp_path, *, source=None):
    source = source or authority()
    PostgresAcquisitionState(connect).register_installation(
        github_acquisition_installation_v1(
            source,
            authority_digest=github_authority_digest_v1(source),
            credential_reference="secret://synthetic/github/key",
        ),
        now=NOW,
    )
    PostgresGitHubInstallationAuthorityStore(connect).record(source, recorded_at=NOW)
    store = PostgresSourceConnectionStoreV1(connect, tenant_id=source.tenant_id)
    life = SourceConnectionLifecycleV1(
        connector_installation_id=source.connector_installation_id,
        installation_generation=7,
        canary_item_limit=3,
        commit_transition=store.commit_transition,
    )
    life.record_authorization_ready(
        installation_generation=7,
        secret_reference=SourceSecretReferenceV1(secret_id="vault://synthetic/github/key"),
    )
    life.record_authority_verified(
        installation_generation=7, authority_reference="synthetic-approved"
    )
    life.record_scope_selected(
        installation_generation=7, scope_ids=("repository:501", "repository:902")
    )
    life.record_bounded_canary_passed(installation_generation=7, item_count=1)
    life.record_ready(installation_generation=7)
    life.activate(installation_generation=7)
    life.record_initial_sync_healthy(installation_generation=7)
    ledger = EvidenceLedger(connect, clock=FrozenClock(NOW))
    ledger.register_source(descriptor())
    output = normalized(
        tmp_path, (outcome(page("work_items.json", GitHubCollectionV1.WORK_ITEMS)),)
    )[0]
    receipt = IngestionCoordinator(
        connect,
        ledger,
        clock=lambda: NOW,
        accepted_normalizer_version=versions().normalizer_version,
    ).coordinate_github_v1(
        NormalizedDeliveryV1(
            cluster_id="managed-gh",
            stream_name="normalized.github",
            partition=0,
            offset=1,
            envelope_bytes=output.payload,
        ),
        authority=trusted_github_authority_v1(source),
        active_descriptor=descriptor(),
    )
    assert receipt.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    return source, life, ledger, receipt


def _worker(connect, source):
    return GitHubPreThinkWorker(
        connect,
        tenant_id=source.tenant_id,
        source_instance_id=source.source_instance_id,
        connector_installation_id=source.connector_installation_id,
        clock=FrozenClock(NOW),
    )


@pytest.mark.parametrize(
    "mutation",
    [
        "pause",
        "runtime_pause",
        "successor",
        "scope",
        "action_required",
        "missing_state",
        "unguarded_route",
    ],
)
def test_managed_read_and_both_batch_claims_fence_without_running_projector(
    connection_factory, tmp_path, mutation
):
    source, life, ledger, receipt = _setup(connection_factory, tmp_path)
    result = _worker(connection_factory, source).process_one()
    assert result["ready"] == 1
    if mutation == "unguarded_route":
        with connection_factory() as c:
            c.execute("UPDATE evidence.route_outbox SET route_readiness_policy=NULL")
    principal = PrincipalContext(
        tenant_id=source.tenant_id,
        principal_id=PrincipalId("github-ingestion"),
        policy_version=1,
        compartments=frozenset({"github.repository:501", "github.repository:902"}),
    )
    assert ledger.get(source.tenant_id, receipt.evidence_id, principal) is not None
    authorizer = AuthorizationCoordinator(connection_factory)
    assert authorizer.route_is_currently_authorized(
        tenant_id=source.tenant_id, route_event_id=receipt.route_event_id, principal=principal
    )
    denied = principal.model_copy(update={"compartments": frozenset()})
    assert ledger.get(source.tenant_id, receipt.evidence_id, denied) is None
    assert (
        ledger.claim_outbox(
            source.tenant_id, "minimum-two", 2, NOW + timedelta(minutes=1), minimum=2
        )
        == ()
    )
    batch = ledger.claim_outbox(source.tenant_id, "batch-proof", 1, NOW + timedelta(minutes=1))
    assert len(batch) == 1
    EvidenceLedger(connection_factory, clock=FrozenClock(NOW)).release_outbox_batch(
        source.tenant_id, (batch[0].event_id,), "batch-proof"
    )
    if mutation in {"pause", "unguarded_route"}:
        life.pause(installation_generation=7)
    elif mutation == "action_required":
        life.require_action(installation_generation=7)
    elif mutation == "missing_state":
        with connection_factory() as c:
            c.execute(
                "UPDATE connector_runtime.source_connection_snapshots SET snapshot=snapshot-'state'"
            )
    elif mutation == "runtime_pause":
        with connection_factory() as c:
            c.execute("UPDATE connector_runtime.ingestion_installations SET paused=true")
    elif mutation == "successor":
        successor = SourceConnectionLifecycleV1(
            connector_installation_id=source.connector_installation_id,
            installation_generation=8,
            canary_item_limit=3,
            commit_transition=PostgresSourceConnectionStoreV1(
                connection_factory, tenant_id=source.tenant_id
            ).commit_transition,
        )
        successor.record_authorization_ready(
            installation_generation=8,
            secret_reference=SourceSecretReferenceV1(secret_id="vault://synthetic/github/next"),
        )
    else:
        # Reproduce an in-flight stale READY writer after legitimate scope invalidation.
        with connection_factory() as c:
            prior = c.execute(
                "SELECT authority_version FROM ingestion.scope_authorization_heads "
                "WHERE scope_kind='primary' AND reference_value='501'"
            ).fetchone()[0]
        AuthorizationCoordinator(connection_factory).record_scope_access(
            ScopeAuthorizationV1(
                tenant_id=source.tenant_id,
                source_instance_id=source.source_instance_id,
                scope_kind="primary",
                reference_namespace="github.repository.id",
                reference_value="501",
                authority_version=prior + 1,
                access_state="revoked",
                required_compartments=frozenset(),
            )
        )
        with connection_factory() as c:
            c.execute(
                "UPDATE evidence.evidence_authorization_heads SET authorized=true, "
                "principal_id='stale',principal_policy_version=1,principal_digest=repeat('a',64)"
            )
            c.execute(
                "UPDATE evidence.route_authorization_heads SET authorized=true, "
                "principal_id='stale',principal_policy_version=1,principal_digest=repeat('a',64)"
            )
            c.execute("UPDATE evidence.route_readiness SET current_decision='READY_FOR_THINK'")
    # No worker tick: current source truth, not eventual projection, must deny immediately.
    assert ledger.get(source.tenant_id, receipt.evidence_id, principal) is None
    assert ledger.get_many(source.tenant_id, (receipt.evidence_id,), principal) == ()
    assert ledger.visible_ids(source.tenant_id, (receipt.evidence_id,), principal) == frozenset()
    assert ledger.through_sequence(source.tenant_id, 100, principal) == ()
    assert not authorizer.route_is_currently_authorized(
        tenant_id=source.tenant_id, route_event_id=receipt.route_event_id, principal=principal
    )
    assert ledger.claim_outbox(source.tenant_id, "blocked", 1, NOW + timedelta(minutes=1)) == ()
    assert (
        ledger.claim_outbox_events(
            source.tenant_id, (receipt.route_event_id,), "blocked", NOW + timedelta(minutes=1)
        )
        == ()
    )
    if mutation in {"pause", "unguarded_route"}:
        life.resume_to_ready(installation_generation=7)
        life.activate(installation_generation=7)
        life.record_initial_sync_healthy(installation_generation=7)
        assert _worker(connection_factory, source).process_one()["ready"] == 1
        assert ledger.get(source.tenant_id, receipt.evidence_id, principal) is not None
    elif mutation == "scope":
        assert _worker(connection_factory, source).process_one()["ready"] == 0
        assert ledger.get(source.tenant_id, receipt.evidence_id, principal) is None
    elif mutation == "action_required":
        assert _worker(connection_factory, source).process_one() is None
        assert ledger.get(source.tenant_id, receipt.evidence_id, principal) is None


def test_managed_github_successor_needs_fresh_verified_recapture(connection_factory, tmp_path):
    source, _, ledger, receipt = _setup(connection_factory, tmp_path)
    assert _worker(connection_factory, source).process_one()["ready"] == 1
    with connection_factory() as c:
        prior = c.execute(
            "SELECT authority_version FROM ingestion.scope_authorization_heads "
            "WHERE scope_kind='primary' AND reference_value='501'"
        ).fetchone()[0]
    AuthorizationCoordinator(connection_factory).record_scope_access(
        ScopeAuthorizationV1(
            tenant_id=source.tenant_id,
            source_instance_id=source.source_instance_id,
            scope_kind="primary",
            reference_namespace="github.repository.id",
            reference_value="501",
            authority_version=prior + 1,
            access_state="revoked",
            required_compartments=frozenset(),
            installation_generation=7,
        )
    )
    assert _worker(connection_factory, source).process_one()["ready"] == 0
    successor = authority(installation_generation=8)
    PostgresAcquisitionState(connection_factory).register_installation(
        github_acquisition_installation_v1(
            successor,
            authority_digest=github_authority_digest_v1(successor),
            credential_reference="secret://synthetic/github/next",
        ),
        now=NOW,
    )
    store = PostgresGitHubInstallationAuthorityStore(connection_factory)
    store.record(successor, recorded_at=NOW)
    lifecycle = SourceConnectionLifecycleV1(
        connector_installation_id=source.connector_installation_id,
        installation_generation=8,
        canary_item_limit=3,
        commit_transition=PostgresSourceConnectionStoreV1(
            connection_factory, tenant_id=source.tenant_id
        ).commit_transition,
    )
    lifecycle.record_authorization_ready(
        installation_generation=8,
        secret_reference=SourceSecretReferenceV1(secret_id="vault://synthetic/github/next"),
    )
    lifecycle.record_authority_verified(
        installation_generation=8, authority_reference="approved-eight"
    )
    lifecycle.record_scope_selected(
        installation_generation=8, scope_ids=("repository:501", "repository:902")
    )
    lifecycle.record_bounded_canary_passed(installation_generation=8, item_count=1)
    lifecycle.record_ready(installation_generation=8)
    lifecycle.activate(installation_generation=8)
    lifecycle.record_initial_sync_healthy(installation_generation=8)
    assert _worker(connection_factory, source).process_one()["ready"] == 0
    with pytest.raises(GitHubAuthorityUnavailable):
        store.load(
            AuthorityAssertionV1(
                tenant_id=source.tenant_id,
                source_instance_id=source.source_instance_id,
                connector_installation_id=source.connector_installation_id,
                installation_generation=7,
                source_type="github",
            )
        )
    wire = normalized(tmp_path, (outcome(page("work_items.json", GitHubCollectionV1.WORK_ITEMS)),))[
        0
    ].payload
    coordinator = IngestionCoordinator(
        connection_factory,
        ledger,
        clock=lambda: NOW,
        accepted_normalizer_version=versions().normalizer_version,
    )
    stale = coordinator.coordinate_github_v1(
        NormalizedDeliveryV1(
            cluster_id="managed-gh",
            stream_name="normalized.github",
            partition=0,
            offset=98,
            envelope_bytes=wire,
        ),
        authority=trusted_github_authority_v1(successor),
        active_descriptor=descriptor(),
    )
    assert stale.outcome == "QUARANTINED"
    envelope = deserialize_normalized_envelope(wire)
    corrected = envelope.model_copy(
        update={
            "root": envelope.root.model_copy(
                update={
                    "authority_assertion": envelope.authority_assertion.model_copy(
                        update={"installation_generation": 8}
                    )
                }
            )
        }
    )
    fresh = coordinator.coordinate_github_v1(
        NormalizedDeliveryV1(
            cluster_id="managed-gh",
            stream_name="normalized.github",
            partition=0,
            offset=99,
            envelope_bytes=serialize_normalized_envelope_v1(corrected),
        ),
        authority=trusted_github_authority_v1(successor),
        active_descriptor=descriptor(),
    )
    assert fresh.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    assert fresh.evidence_id == receipt.evidence_id
    assert _worker(connection_factory, successor).process_one()["ready"] == 1
    assert _worker(connection_factory, successor).process_one()["ready"] == 1
    with connection_factory() as c:
        assert c.execute(
            "SELECT installation_generation,attempt_number FROM ingestion.grounding_readiness_work"
        ).fetchone() == (7, 1)
        assert c.execute("SELECT count(*) FROM evidence.items").fetchone() == (1,)
        assert c.execute("SELECT count(*) FROM evidence.append_receipts").fetchone() == (1,)


def test_managed_worker_runs_under_exact_non_owner_database_role(tmp_path):
    with _disposable_database() as (database_url, roles, passwords):
        source, _, _, _ = _setup(lambda: psycopg.connect(database_url), tmp_path)

        def restricted_connect():
            return psycopg.connect(
                database_url,
                user=roles["identity-repair-redrive"],
                password=passwords["identity-repair-redrive"],
            )

        result = _worker(restricted_connect, source).process_one()
        with psycopg.connect(database_url) as c:
            attempts = c.execute(
                "SELECT failure_reason FROM ingestion.grounding_attempts"
            ).fetchall()
        assert result["ready"] == 1, (result, attempts)
        with restricted_connect() as c:
            c.execute("SELECT set_config('fyralis.tenant_id','tenant-other',true)")
            assert c.execute(
                "SELECT count(*) FROM ingestion.grounding_readiness_work"
            ).fetchone() == (0,)


def test_expired_lease_recovery_requires_resumed_source_authority(connection_factory, tmp_path):
    source, life, ledger, receipt = _setup(connection_factory, tmp_path)
    assert _worker(connection_factory, source).process_one()["ready"] == 1
    initial = ledger.claim_outbox(source.tenant_id, "previous", 1, NOW + timedelta(seconds=30))
    assert len(initial) == 1
    life.pause(installation_generation=7)
    restarted = EvidenceLedger(connection_factory, clock=FrozenClock(NOW + timedelta(minutes=1)))
    assert (
        restarted.claim_outbox_events(
            source.tenant_id, (receipt.route_event_id,), "recovered", NOW + timedelta(minutes=2)
        )
        == ()
    )
    life.resume_to_ready(installation_generation=7)
    life.activate(installation_generation=7)
    life.record_initial_sync_healthy(installation_generation=7)
    assert _worker(connection_factory, source).process_one()["ready"] == 1
    assert (
        len(
            restarted.claim_outbox_events(
                source.tenant_id, (receipt.route_event_id,), "recovered", NOW + timedelta(minutes=2)
            )
        )
        == 1
    )


def test_managed_grounder_never_claims_another_source(connection_factory, tmp_path):
    source, _, _, _ = _setup(connection_factory, tmp_path)
    other = seed_jira_work(connection_factory)
    assert _worker(connection_factory, source).process_one()["grounded"] == 1
    with connection_factory() as c:
        assert c.execute(
            "SELECT current_state,attempt_number FROM ingestion.grounding_readiness_work "
            "WHERE grounding_work_id=%s",
            (other,),
        ).fetchone() == ("PENDING_GROUNDING", 0)


def test_unrouted_historical_github_custody_cannot_bypass_current_read_fence(
    connection_factory, tmp_path
):
    source, life, ledger, _ = _setup(connection_factory, tmp_path)
    assert _worker(connection_factory, source).process_one()["ready"] == 1
    wire = normalized(tmp_path, (outcome(page("work_items.json", GitHubCollectionV1.WORK_ITEMS)),))[
        0
    ].payload
    envelope = deserialize_normalized_envelope(wire)
    payload = envelope.root.payload
    older = payload.source_updated_at - timedelta(seconds=1)
    historical = payload.model_copy(
        update={
            "revision_key": older.isoformat(),
            "revision_order": payload.revision_order - 1,
            "source_updated_at": older,
        }
    )
    command = derive_evidence_append_command_assertion_v1(
        trusted_github_authority_v1(source).installation,
        source_item_key=historical.source_item_key,
        revision_key=historical.revision_key,
    )
    historical_wire = envelope.model_copy(
        update={
            "root": envelope.root.model_copy(
                update={"payload": historical, "command_id_assertion": str(command.command_id)}
            )
        }
    )
    receipt = IngestionCoordinator(
        connection_factory,
        ledger,
        clock=lambda: NOW,
        accepted_normalizer_version=versions().normalizer_version,
    ).coordinate_github_v1(
        NormalizedDeliveryV1(
            cluster_id="managed-gh",
            stream_name="normalized.github",
            partition=0,
            offset=9,
            envelope_bytes=serialize_normalized_envelope_v1(historical_wire),
        ),
        authority=trusted_github_authority_v1(source),
        active_descriptor=descriptor(),
    )
    assert receipt.outcome == "NO_ROUTE_COMPLETE"
    principal = PrincipalContext(
        tenant_id=source.tenant_id,
        principal_id=PrincipalId("github-ingestion"),
        policy_version=1,
        compartments=frozenset({"github.repository:501", "github.repository:902"}),
    )
    assert ledger.get_for_grounding(source.tenant_id, receipt.evidence_id, principal) is not None
    life.pause(installation_generation=7)
    assert ledger.get(source.tenant_id, receipt.evidence_id, principal) is None
    assert ledger.get_many(source.tenant_id, (receipt.evidence_id,), principal) == ()


def test_stale_generation_cannot_overwrite_successor_authority_with_a_higher_version(
    connection_factory, tmp_path
):
    source, _, _, _ = _setup(connection_factory, tmp_path)
    worker = _worker(connection_factory, source)
    assert worker.process_one()["ready"] == 1
    authorizer = AuthorizationCoordinator(connection_factory)
    with connection_factory() as c:
        scope_version = c.execute(
            "SELECT authority_version FROM ingestion.scope_authorization_heads "
            "WHERE scope_kind='primary' AND reference_value='501'"
        ).fetchone()[0]
        installation_version = c.execute(
            "SELECT authority_version FROM ingestion.installation_authorization_heads"
        ).fetchone()[0]
    denial = ScopeAuthorizationV1(
        tenant_id=source.tenant_id,
        source_instance_id=source.source_instance_id,
        scope_kind="primary",
        reference_namespace="github.repository.id",
        reference_value="501",
        authority_version=scope_version + 1,
        access_state="revoked",
        required_compartments=frozenset(),
        installation_generation=7,
    )
    authorizer.record_scope_access(denial)
    worker._scope(
        "primary",
        "github.repository.id",
        "501",
        True,
        frozenset({"github.repository:501"}),
        generation=6,
    )
    with pytest.raises(ValueError, match="generation is stale"):
        authorizer.record_scope_access(
            denial.model_copy(
                update={
                    "access_state": "allowed",
                    "authority_version": scope_version + 2,
                    "installation_generation": 6,
                }
            )
        )
    with pytest.raises(ValueError, match="generation is stale"):
        authorizer.record_installation(
            InstallationAuthorizationV1(
                tenant_id=source.tenant_id,
                source_instance_id=source.source_instance_id,
                connector_installation_id=source.connector_installation_id,
                installation_generation=6,
                authority_version=installation_version + 1,
                active=True,
            )
        )
    assert worker.process_one()["ready"] == 0
    with connection_factory() as c:
        assert c.execute(
            "SELECT access_state,installation_generation FROM ingestion.scope_authorization_heads "
            "WHERE scope_kind='primary' AND reference_value='501'"
        ).fetchone() == ("revoked", 7)
