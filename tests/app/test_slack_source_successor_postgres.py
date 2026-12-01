"""Slack source successor correction through actual V3 custody and canonical authority."""

from datetime import timedelta

import psycopg
import pytest

from fyralis.app.authorization import (
    AuthorizationCoordinator,
    InstallationAuthorizationV1,
    ScopeAuthorizationV1,
)
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.source_connection_lifecycle import SourceSecretReferenceV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_prethink import ManagedSourcePreThinkWorker
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, PrincipalContext
from tests.app import test_slack_v3_ingestion_capability as pipeline
from tests.app.test_managed_source_prethink_postgres import _healthy_lifecycle
from tests.deployment.test_database_access_postgres import _disposable_database


def test_native_verified_slack_successor_recovers_higher_old_authority_versions(monkeypatch):
    with _disposable_database() as (database_url, roles, passwords):

        def connection_factory():
            return psycopg.connect(database_url)

        def authority_connect():
            connection = psycopg.connect(
                database_url,
                user=roles["identity-repair-redrive"],
                password=passwords["identity-repair-redrive"],
            )
            bind_tenant_session(connection, pipeline._authority().tenant_id)
            return connection

        pipeline.seed_slack_v3_capability(connection_factory, authority_connect=authority_connect)
        native = pipeline._authority()
        lifecycle = _healthy_lifecycle(
            connection_factory,
            tenant=native.tenant_id,
            connector=native.connector_installation_id,
            scope="C-ALLOWED",
        )

        def worker():
            return ManagedSourcePreThinkWorker(
                authority_connect,
                tenant_id=native.tenant_id,
                source_instance_id=native.source_instance_id,
                connector_installation_id=native.connector_installation_id,
                source_type="slack",
                clock=FrozenClock(pipeline.CAPTURED_AT),
            )

        assert worker().process_one()["ready"] == 1
        authorization = AuthorizationCoordinator(connection_factory)
        authorization.record_installation(
            InstallationAuthorizationV1(
                tenant_id=native.tenant_id,
                source_instance_id=native.source_instance_id,
                connector_installation_id=native.connector_installation_id,
                installation_generation=3,
                authority_version=10,
                active=False,
            )
        )
        authorization.record_scope_access(
            ScopeAuthorizationV1(
                tenant_id=native.tenant_id,
                source_instance_id=native.source_instance_id,
                scope_kind="primary",
                reference_namespace="slack.channel.id",
                reference_value="C-ALLOWED",
                authority_version=10,
                access_state="revoked",
                required_compartments=frozenset(),
                installation_generation=3,
            )
        )
        lifecycle.disconnect(installation_generation=3)
        store = PostgresSourceConnectionStoreV1(connection_factory, tenant_id=native.tenant_id)
        successor = store.start_successor(
            connector_installation_id=native.connector_installation_id, predecessor_generation=3
        )
        successor.record_authorization_ready(
            installation_generation=4,
            secret_reference=SourceSecretReferenceV1(
                secret_id="secret://synthetic/slack-successor"
            ),
        )
        successor.record_authority_verified(
            installation_generation=4, authority_reference=native.workspace_id
        )
        successor.record_scope_selected(installation_generation=4, scope_ids=("C-ALLOWED",))
        successor.record_bounded_canary_passed(installation_generation=4, item_count=1)
        successor.record_ready(installation_generation=4)
        with pytest.raises(PermissionError, match="verified native approval"):
            pipeline.seed_slack_v3_capability(
                connection_factory, installation_generation=4, authority_connect=authority_connect
            )
        successor.activate(installation_generation=4)
        original = AuthorizationCoordinator.record_scope_access

        def interrupted(self, item):
            if item.scope_kind == "installation" and item.installation_generation == 4:
                raise RuntimeError("synthetic projection interruption")
            return original(self, item)

        with monkeypatch.context() as patch:
            patch.setattr(AuthorizationCoordinator, "record_scope_access", interrupted)
            with pytest.raises(RuntimeError, match="projection interruption"):
                pipeline.seed_slack_v3_capability(
                    connection_factory,
                    installation_generation=4,
                    authority_connect=authority_connect,
                )
        # A failed late projection step cannot leave a partly promoted source grant.
        with connection_factory() as connection:
            assert connection.execute(
                "SELECT installation_generation,authority_version,active "
                "FROM ingestion.installation_authorization_heads"
            ).fetchone() == (3, 10, False)
            assert connection.execute(
                "SELECT access_state,installation_generation "
                "FROM ingestion.scope_authorization_heads WHERE scope_kind='primary'"
            ).fetchone() == ("revoked", 3)
        pipeline.seed_slack_v3_capability(
            connection_factory, installation_generation=4, authority_connect=authority_connect
        )
        assert worker().process_one()["ready"] == 1
        with connection_factory() as connection:
            assert connection.execute(
                "SELECT installation_generation,authority_version,active "
                "FROM ingestion.installation_authorization_heads"
            ).fetchone() == (4, 11, True)
            assert connection.execute(
                "SELECT access_state,installation_generation "
                "FROM ingestion.scope_authorization_heads WHERE scope_kind='primary'"
            ).fetchone() == ("allowed", 4)
            assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (1,)
            assert connection.execute(
                "SELECT count(*) FROM ingestion.normalized_delivery_receipts "
                "WHERE validated_authority->>'installation_generation'='4'"
            ).fetchone() == (1,)

        ledger = EvidenceLedger(connection_factory, clock=FrozenClock(pipeline.CAPTURED_AT))
        principal = PrincipalContext(
            tenant_id=native.tenant_id,
            principal_id="slack-service-proof",
            compartments=frozenset({"slack.channel:C-ALLOWED"}),
            policy_version=1,
        )
        with connection_factory() as connection:
            evidence_id = connection.execute("SELECT evidence_id FROM evidence.items").fetchone()[0]
        assert ledger.get(native.tenant_id, evidence_id, principal) is not None
        authorization.record_scope_access(
            ScopeAuthorizationV1(
                tenant_id=native.tenant_id,
                source_instance_id=native.source_instance_id,
                scope_kind="primary",
                reference_namespace="slack.channel.id",
                reference_value="C-ALLOWED",
                authority_version=20,
                access_state="revoked",
                required_compartments=frozenset(),
                installation_generation=4,
            )
        )
        # A fresh normalizer/coordinator factory for the same generation may replay, never regrant.
        pipeline.seed_slack_v3_capability(
            connection_factory, installation_generation=4, authority_connect=authority_connect
        )
        assert worker().process_one()["ready"] == 0
        assert ledger.get(native.tenant_id, evidence_id, principal) is None
        assert (
            ledger.claim_outbox(
                native.tenant_id, "denied-slack", 1, pipeline.CAPTURED_AT + timedelta(minutes=1)
            )
            == ()
        )
