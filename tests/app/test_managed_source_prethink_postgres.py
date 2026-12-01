"""Provider-free V3 custody through native pre-Think read/admission proof.

The existing source pipeline cases retain the real fixture bytes and normalizer /
coordinator boundary.  This adds only the managed lifecycle and shared pre-Think
boundary; it performs no real-provider, broker, model or production qualification.
"""

import os
from datetime import timedelta

import psycopg
import pytest

from fyralis.app.authorization import AuthorizationCoordinator, ScopeAuthorizationV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_prethink import ManagedSourcePreThinkWorker
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import (
    FrozenClock,
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    TenantId,
)
from tests.app import test_jira_v3_ingestion_capability as jira_pipeline
from tests.app import test_slack_v3_ingestion_capability as slack_pipeline
from tests.deployment.test_database_access_postgres import _disposable_database


def _healthy_lifecycle(connect, *, tenant, connector, scope):
    lifecycle = SourceConnectionLifecycleV1(
        connector_installation_id=connector,
        installation_generation=3,
        canary_item_limit=3,
        commit_transition=PostgresSourceConnectionStoreV1(
            connect, tenant_id=tenant
        ).commit_transition,
    )
    lifecycle.record_authorization_ready(
        installation_generation=3,
        secret_reference=SourceSecretReferenceV1(secret_id="vault://synthetic/prethink"),
    )
    lifecycle.record_authority_verified(
        installation_generation=3, authority_reference="synthetic-v3-approved"
    )
    lifecycle.record_scope_selected(installation_generation=3, scope_ids=(scope,))
    lifecycle.record_bounded_canary_passed(installation_generation=3, item_count=1)
    lifecycle.record_ready(installation_generation=3)
    lifecycle.activate(installation_generation=3)
    lifecycle.record_initial_sync_healthy(installation_generation=3)
    return lifecycle


def _durable_counts(connect):
    with connect() as connection:
        return tuple(
            connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
            for table in (
                "evidence.items",
                "evidence.route_outbox",
                "ingestion.grounding_readiness_work",
                "objects.objects",
                "ingestion.installation_authorization_heads",
                "ingestion.scope_authorization_heads",
            )
        )


@pytest.mark.parametrize("source_type", ("jira", "slack"))
def test_managed_source_v3_native_read_admission_restart_and_immediate_fences(
    connection_factory, source_type
):
    pipeline = jira_pipeline if source_type == "jira" else slack_pipeline
    seed = getattr(pipeline, f"seed_{source_type}_v3_capability")
    if source_type == "slack":
        seed(connection_factory, file_capture=False)
    else:
        seed(connection_factory)
    authority = pipeline._authority()
    installation = authority.installation if source_type == "jira" else authority
    tenant = installation.tenant_id
    source = installation.source_instance_id
    connector = installation.connector_installation_id
    primary = "10001" if source_type == "jira" else "C-ALLOWED"
    namespace = "jira.project.id" if source_type == "jira" else "slack.channel.id"
    compartment = f"jira.project:{primary}" if source_type == "jira" else f"slack.channel:{primary}"
    now = pipeline.CAPTURED_AT
    _healthy_lifecycle(
        connection_factory,
        tenant=tenant,
        connector=connector,
        scope=f"project:{primary}" if source_type == "jira" else f"channel:{primary}",
    )

    def worker(**overrides):
        options = dict(
            tenant_id=tenant,
            source_instance_id=source,
            connector_installation_id=connector,
            source_type=source_type,
            clock=FrozenClock(now),
        )
        options.update(overrides)
        return ManagedSourcePreThinkWorker(connection_factory, **options)

    with connection_factory() as connection:
        evidence_id, route_id, work_id = connection.execute(
            "SELECT evidence_id, route_event_id, grounding_work_id "
            "FROM ingestion.grounding_readiness_work "
            "WHERE tenant_id=%s AND source_instance_id=%s",
            (tenant, source),
        ).fetchone()
        witness = connection.execute(
            "SELECT validated_authority FROM ingestion.normalized_delivery_receipts "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (tenant, evidence_id),
        ).fetchone()[0]
    assert witness["source_type"] == source_type
    assert witness["installation_generation"] == 3
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(now))
    principal = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId(f"{source_type}-ingestion"),
        policy_version=1,
        compartments=frozenset({compartment}),
    )
    authorizer = AuthorizationCoordinator(connection_factory, clock=FrozenClock(now))
    assert ledger.get(tenant, evidence_id, principal) is None
    result = worker().process_one()
    assert result is not None and result["ready"] == 1
    assert result["grounded"] == 1

    def assert_visible():
        assert ledger.get(tenant, evidence_id, principal) is not None
        assert len(ledger.get_many(tenant, (evidence_id,), principal)) == 1
        assert ledger.visible_ids(tenant, (evidence_id,), principal) == frozenset({evidence_id})
        assert authorizer.route_is_currently_authorized(
            tenant_id=tenant, route_event_id=route_id, principal=principal
        )

    def assert_fenced():
        assert ledger.get(tenant, evidence_id, principal) is None
        assert ledger.get_many(tenant, (evidence_id,), principal) == ()
        assert ledger.visible_ids(tenant, (evidence_id,), principal) == frozenset()
        assert ledger.through_sequence(tenant, 100, principal) == ()
        assert not authorizer.route_is_currently_authorized(
            tenant_id=tenant, route_event_id=route_id, principal=principal
        )
        assert ledger.claim_outbox(tenant, "blocked", 1, now + timedelta(minutes=1)) == ()
        assert (
            ledger.claim_outbox_events(tenant, (route_id,), "blocked", now + timedelta(minutes=1))
            == ()
        )

    assert_visible()
    denied = principal.model_copy(update={"compartments": frozenset()})
    assert ledger.get(tenant, evidence_id, denied) is None
    assert not authorizer.route_is_currently_authorized(
        tenant_id=tenant, route_event_id=route_id, principal=denied
    )
    wrong_tenant = TenantId("tenant-prethink-unrelated")
    assert (
        ledger.get(
            wrong_tenant, evidence_id, principal.model_copy(update={"tenant_id": wrong_tenant})
        )
        is None
    )
    before = _durable_counts(connection_factory)
    assert worker(tenant_id=wrong_tenant).process_one() is None
    assert worker(source_instance_id=SourceInstanceId("unrelated:source")).process_one() is None
    assert _durable_counts(connection_factory) == before
    restarted = worker().process_one()
    assert restarted is not None and restarted["grounded"] == 0 and restarted["ready"] == 1
    assert _durable_counts(connection_factory) == before
    assert (
        ledger.claim_outbox(tenant, "minimum-two", 2, now + timedelta(minutes=1), minimum=2) == ()
    )
    claimed = ledger.claim_outbox(tenant, "batch", 1, now + timedelta(minutes=1))
    assert len(claimed) == 1 and claimed[0].event_id == route_id
    ledger.release_outbox_batch(tenant, (route_id,), "batch")
    claimed = ledger.claim_outbox_events(
        tenant, (route_id,), "explicit-batch", now + timedelta(minutes=1)
    )
    assert len(claimed) == 1
    ledger.release_outbox_batch(tenant, (route_id,), "explicit-batch")

    # Restore lifecycle ownership as a fresh process; pause must fence already READY
    # reads and both native claim APIs before any projector is allowed to run.
    lifecycle = PostgresSourceConnectionStoreV1(connection_factory, tenant_id=tenant).load(
        connector_installation_id=connector, installation_generation=3
    )
    assert lifecycle is not None
    lifecycle.pause(installation_generation=3)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT current_state FROM ingestion.grounding_readiness_work "
            "WHERE grounding_work_id=%s",
            (work_id,),
        ).fetchone() == ("READY_FOR_THINK",)
    assert_fenced()
    lifecycle.resume_to_ready(installation_generation=3)
    lifecycle.activate(installation_generation=3)
    lifecycle.record_initial_sync_healthy(installation_generation=3)
    assert_visible()

    with connection_factory() as connection:
        previous_version = connection.execute(
            "SELECT authority_version FROM ingestion.scope_authorization_heads "
            "WHERE tenant_id=%s AND source_instance_id=%s AND scope_kind='primary' "
            "AND reference_namespace=%s AND reference_value=%s",
            (tenant, source, namespace, primary),
        ).fetchone()[0]
    authorizer.record_scope_access(
        ScopeAuthorizationV1(
            tenant_id=tenant,
            source_instance_id=source,
            scope_kind="primary",
            reference_namespace=namespace,
            reference_value=primary,
            authority_version=previous_version + 1,
            access_state="revoked",
            required_compartments=frozenset(),
            installation_generation=3,
        )
    )
    assert_fenced()
    assert worker().process_one()["ready"] == 0
    assert_fenced()
    # The exact explicit correction, rather than a restart, restores scope authority.
    authorizer.record_scope_access(
        ScopeAuthorizationV1(
            tenant_id=tenant,
            source_instance_id=source,
            scope_kind="primary",
            reference_namespace=namespace,
            reference_value=primary,
            authority_version=previous_version + 2,
            access_state="allowed",
            required_compartments=frozenset({compartment}),
            installation_generation=3,
        )
    )
    assert worker().process_one()["ready"] == 1
    assert_visible()


@pytest.mark.parametrize("source_type", ("jira", "slack"))
def test_managed_source_projector_uses_exact_nonowner_role_and_typed_authority_rls(
    source_type, monkeypatch
):
    monkeypatch.setenv(
        "FYRALIS_PR1C_ADMIN_URL",
        os.environ.get("FYRALIS_TEST_ADMIN_DSN", "postgresql:///postgres"),
    )
    with _disposable_database() as (database_url, roles, passwords):
        pipeline = jira_pipeline if source_type == "jira" else slack_pipeline
        seed = getattr(pipeline, f"seed_{source_type}_v3_capability")

        def connect():
            return psycopg.connect(database_url)

        if source_type == "slack":
            seed(connect, file_capture=False)
        else:
            seed(connect)
        authority = pipeline._authority()
        installation = authority.installation if source_type == "jira" else authority
        _healthy_lifecycle(
            connect,
            tenant=installation.tenant_id,
            connector=installation.connector_installation_id,
            scope="project:10001" if source_type == "jira" else "channel:C-ALLOWED",
        )

        def restricted_connect():
            return psycopg.connect(
                database_url,
                user=roles["identity-repair-redrive"],
                password=passwords["identity-repair-redrive"],
            )

        worker = ManagedSourcePreThinkWorker(
            restricted_connect,
            tenant_id=installation.tenant_id,
            source_instance_id=installation.source_instance_id,
            connector_installation_id=installation.connector_installation_id,
            source_type=source_type,
            clock=FrozenClock(pipeline.CAPTURED_AT),
        )
        result = worker.process_one()
        assert result is not None and result["grounded"] == 1 and result["ready"] == 1
        # The actual restricted projector has consumed the typed authority. Its read
        # grant must remain tenant-fenced rather than exposing another tenant's row.
        table = f"connector_runtime.{source_type}_installation_authorities"
        with restricted_connect() as connection:
            assert connection.execute(
                "SELECT rolsuper,rolbypassrls FROM pg_roles WHERE rolname=current_user"
            ).fetchone() == (False, False)
            connection.execute(
                "SELECT set_config('fyralis.tenant_id',%s,true)", (installation.tenant_id,)
            )
            assert connection.execute(
                f"SELECT count(*) FROM {table} WHERE source_instance_id=%s",
                (installation.source_instance_id,),
            ).fetchone() == (1,)
            connection.execute("SELECT set_config('fyralis.tenant_id','tenant-unrelated',true)")
            assert connection.execute(
                f"SELECT count(*) FROM {table} WHERE source_instance_id=%s",
                (installation.source_instance_id,),
            ).fetchone() == (0,)


def test_jira_native_successor_canonical_witness_promotes_head_and_reaches_ready(
    connection_factory,
):
    jira_pipeline.seed_jira_v3_capability(connection_factory)
    authority = jira_pipeline._authority()
    native = authority.installation
    lifecycle = _healthy_lifecycle(
        connection_factory,
        tenant=native.tenant_id,
        connector=native.connector_installation_id,
        scope="10001",
    )

    def worker():
        return ManagedSourcePreThinkWorker(
            connection_factory,
            tenant_id=native.tenant_id,
            source_instance_id=native.source_instance_id,
            connector_installation_id=native.connector_installation_id,
            source_type="jira",
            clock=FrozenClock(jira_pipeline.CAPTURED_AT),
        )

    assert worker().process_one()["ready"] == 1
    lifecycle.disconnect(installation_generation=3)
    store = PostgresSourceConnectionStoreV1(connection_factory, tenant_id=native.tenant_id)
    successor = store.start_successor(
        connector_installation_id=native.connector_installation_id,
        predecessor_generation=3,
    )
    successor.record_authorization_ready(
        installation_generation=4,
        secret_reference=SourceSecretReferenceV1(secret_id="secret://synthetic/jira-successor"),
    )
    successor.record_authority_verified(
        installation_generation=4, authority_reference="same-approved-account"
    )
    successor.record_scope_selected(installation_generation=4, scope_ids=("10001",))
    successor.record_bounded_canary_passed(installation_generation=4, item_count=1)
    successor.record_ready(installation_generation=4)
    successor.activate(installation_generation=4)
    # The real V3 normalizer/coordinator observer must acknowledge a fresh successor delivery,
    # preserving the original Evidence/work identity while attesting the new verified generation.
    jira_pipeline.seed_jira_v3_capability(connection_factory, installation_generation=4)
    assert worker().process_one()["ready"] == 1
    assert worker().process_one()["ready"] == 1
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT installation_generation FROM ingestion.installation_authorization_heads"
        ).fetchone() == (4,)
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (1,)
        assert connection.execute(
            "SELECT installation_generation,current_state FROM ingestion.grounding_readiness_work"
        ).fetchall() == [(3, "READY_FOR_THINK")]
        witness = connection.execute(
            "SELECT count(*) FROM ingestion.normalized_delivery_receipts "
            "WHERE validated_authority->>'installation_generation'='4' "
            "AND outcome='EVIDENCE_STORED_PENDING_GROUNDING'"
        ).fetchone()[0]
        assert witness == 1
