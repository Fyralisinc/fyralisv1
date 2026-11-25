from __future__ import annotations

from datetime import UTC, datetime

import psycopg
import pytest

from fyralis.app.database_access import bind_tenant_session
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, TenantId
from tests.deployment.test_database_access_postgres import _disposable_database
from tests.evidence.conftest import candidate, source_descriptor


@pytest.mark.postgres
def test_every_tenant_table_has_one_fail_closed_rls_policy() -> None:
    with _disposable_database() as (database_url, _roles, _passwords):
        with psycopg.connect(database_url, autocommit=True) as admin:
            rows = admin.execute(
                """
                SELECT namespace.nspname, relation.relname, relation.relrowsecurity,
                       count(policy.policyname), min(policy.qual), min(policy.with_check)
                FROM pg_class AS relation
                JOIN pg_namespace AS namespace ON namespace.oid = relation.relnamespace
                JOIN pg_attribute AS attribute
                  ON attribute.attrelid = relation.oid
                 AND attribute.attname = 'tenant_id'
                 AND NOT attribute.attisdropped
                LEFT JOIN pg_policies AS policy
                  ON policy.schemaname = namespace.nspname
                 AND policy.tablename = relation.relname
                 AND policy.policyname = 'fyralis_tenant_isolation'
                WHERE namespace.nspname IN (
                    'connector_runtime', 'evidence', 'ingestion', 'memory', 'objects',
                    'retrieval', 'semantic_runs', 'tool_execution', 'workflow_assimilation',
                    'workflow_reconciliation'
                )
                  AND relation.relkind = 'r'
                GROUP BY namespace.nspname, relation.relname, relation.relrowsecurity
                ORDER BY namespace.nspname, relation.relname
                """
            ).fetchall()
        assert rows
        assert all(enabled and policy_count == 1 for _, _, enabled, policy_count, _, _ in rows)
        for _, _, _, _, using_expression, check_expression in rows:
            assert using_expression is not None and "fyralis.tenant_id" in using_expression
            assert check_expression is not None and "fyralis.tenant_id" in check_expression
            assert "tenant_id" in using_expression and "tenant_id" in check_expression


@pytest.mark.postgres
def test_runtime_role_without_or_with_wrong_tenant_context_sees_no_other_tenant() -> None:
    with _disposable_database() as (database_url, roles, passwords):
        now = FrozenClock(datetime(2026, 9, 30, tzinfo=UTC))
        ledger = EvidenceLedger(lambda: psycopg.connect(database_url), clock=now)
        for tenant, source in (("tenant-policy", "policy-source"), ("tenant-other", "other")):
            tenant_id = TenantId(tenant)
            ledger.register_source(source_descriptor(tenant_id, source))
            ledger.append(candidate(tenant_id, source, "item-1", "r1"), f"append-{tenant}")

        with psycopg.connect(
            database_url,
            user=roles["evidence-coordinator"],
            password=passwords["evidence-coordinator"],
            autocommit=True,
        ) as connection:
            assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (0,)
            bind_tenant_session(connection, "tenant-policy")
            assert connection.execute(
                "SELECT array_agg(tenant_id ORDER BY tenant_id) FROM evidence.items"
            ).fetchone() == (["tenant-policy"],)
            result = connection.execute(
                "UPDATE evidence.source_items SET updated_at = updated_at "
                "WHERE tenant_id = 'tenant-other'"
            )
            assert result.rowcount == 0


@pytest.mark.postgres
def test_runtime_role_cannot_insert_a_row_for_another_tenant() -> None:
    with (
        _disposable_database() as (database_url, roles, passwords),
        psycopg.connect(
            database_url,
            user=roles["evidence-coordinator"],
            password=passwords["evidence-coordinator"],
            autocommit=True,
        ) as connection,
    ):
        bind_tenant_session(connection, "tenant-policy")
        with pytest.raises(psycopg.errors.InsufficientPrivilege, match="row-level security"):
            connection.execute(
                """
                    INSERT INTO evidence.tenant_sequences (tenant_id, last_evidence_sequence)
                    VALUES ('tenant-other', 0)
                    """
            )


def test_tenant_session_binding_rejects_ambiguous_or_active_connections(
    connection_factory,
) -> None:
    with connection_factory() as connection:
        with pytest.raises(ValueError, match="normalized"):
            bind_tenant_session(connection, " tenant-policy")
        connection.execute("SELECT 1")
        with pytest.raises(RuntimeError, match="idle"):
            bind_tenant_session(connection, "tenant-policy")
