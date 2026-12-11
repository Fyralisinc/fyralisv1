from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
import pytest
from psycopg import sql

from fyralis.app.database_access import (
    DATABASE_ROLE_NAMES,
    apply_database_access_policy,
    inspect_database_access_policy,
)
from fyralis.app.migrations import apply_migrations
from fyralis.evidence import EvidenceLedger, RouteReadinessPolicy
from fyralis.foundation import TenantId
from fyralis.objects import ObjectKind, ObjectRegistry, RegisterObjectRequest, SourceReferenceInput
from tests.evidence.conftest import candidate, source_descriptor


@contextmanager
def _disposable_database() -> Iterator[tuple[str, dict[str, str], dict[str, str]]]:
    admin_url = os.environ.get("FYRALIS_PR1C_ADMIN_URL")
    if admin_url is None:
        pytest.skip("set FYRALIS_PR1C_ADMIN_URL to a disposable PostgreSQL 16 administrator")
    suffix = uuid.uuid4().hex[:12]
    database = f"fyralis_pr1c_{suffix}"
    roles = {role: f"fyralis_{role.replace('-', '_')}_{suffix}" for role in DATABASE_ROLE_NAMES}
    passwords = {role: uuid.uuid4().hex for role in DATABASE_ROLE_NAMES}
    with psycopg.connect(admin_url, autocommit=True) as admin:
        for principal, role in roles.items():
            admin.execute(
                sql.SQL(
                    "CREATE ROLE {} LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE "
                    "NOREPLICATION NOBYPASSRLS PASSWORD {}"
                ).format(sql.Identifier(role), sql.Literal(passwords[principal])),
            )
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
        owned_oid = admin.execute(
            "SELECT oid FROM pg_database WHERE datname=%s", (database,)
        ).fetchone()[0]
    database_url = f"{admin_url.rsplit('/', 1)[0]}/{database}"
    try:
        with psycopg.connect(database_url, autocommit=True) as admin:
            admin.execute("CREATE EXTENSION vector")
            admin.execute(
                sql.SQL("GRANT CONNECT, CREATE ON DATABASE {} TO {}").format(
                    sql.Identifier(database), sql.Identifier(roles["migrator"])
                )
            )
            admin.execute(sql.SQL("SET ROLE {}").format(sql.Identifier(roles["migrator"])))
            apply_migrations(admin)
            admin.execute("RESET ROLE")
            admin.execute(
                sql.SQL("GRANT SELECT (content) ON evidence.items TO {}").format(
                    sql.Identifier(roles["evidence-coordinator"])
                )
            )
            EvidenceLedger(lambda: psycopg.connect(database_url)).register_source(
                source_descriptor(TenantId("tenant-policy"), "policy-source")
            )
            admin.execute(
                """
                INSERT INTO connector_runtime.ingestion_installations (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, source_type, authority_digest,
                    credential_reference, enabled, max_concurrent_leases, updated_at
                ) VALUES
                    ('tenant-policy', 'jira:policy', 'jira-policy', 1, 'jira', %s,
                     'secret://synthetic/jira-policy', true, 1, now()),
                    ('tenant-other', 'jira:other', 'jira-other', 1, 'jira', %s,
                     'secret://synthetic/jira-other', true, 1, now()),
                    ('tenant-policy', 'slack:policy', 'slack-policy', 1, 'slack', %s,
                     'secret://synthetic/slack-policy', true, 1, now()),
                    ('tenant-other', 'slack:other', 'slack-other', 1, 'slack', %s,
                     'secret://synthetic/slack-other', true, 1, now()),
                    ('tenant-policy', 'notion:policy', 'notion-policy', 1, 'notion', %s,
                     'secret://synthetic/notion-policy', true, 1, now()),
                    ('tenant-other', 'notion:other', 'notion-other', 1, 'notion', %s,
                     'secret://synthetic/notion-other', true, 1, now()),
                    ('tenant-policy', 'github:policy', 'github-policy', 1, 'github', %s,
                     'secret://synthetic/github-policy', true, 1, now()),
                    ('tenant-other', 'github:other', 'github-other', 1, 'github', %s,
                     'secret://synthetic/github-other', true, 1, now())
                """,
                (
                    "a" * 64,
                    "b" * 64,
                    "c" * 64,
                    "d" * 64,
                    "e" * 64,
                    "f" * 64,
                    "1" * 64,
                    "2" * 64,
                ),
            )
            admin.execute(
                """
                INSERT INTO connector_runtime.jira_installation_authorities (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, authority_digest, authority_payload, recorded_at
                ) VALUES
                    ('tenant-policy', 'jira:policy', 'jira-policy', 1, %s, '{}'::jsonb, now()),
                    ('tenant-other', 'jira:other', 'jira-other', 1, %s, '{}'::jsonb, now())
                """,
                ("a" * 64, "b" * 64),
            )
            admin.execute(
                """
                INSERT INTO connector_runtime.slack_installation_authorities (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, authority_digest, authority_payload, recorded_at
                ) VALUES
                    ('tenant-policy', 'slack:policy', 'slack-policy', 1, %s, '{}'::jsonb, now()),
                    ('tenant-other', 'slack:other', 'slack-other', 1, %s, '{}'::jsonb, now())
                """,
                ("c" * 64, "d" * 64),
            )
            admin.execute(
                """
                INSERT INTO connector_runtime.notion_installation_authorities (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, authority_kind, authority_digest,
                    authority_payload, recorded_at
                ) VALUES
                    ('tenant-policy', 'notion:policy', 'notion-policy', 1,
                     'pages', %s, '{}'::jsonb, now()),
                    ('tenant-other', 'notion:other', 'notion-other', 1,
                     'data_sources', %s, '{}'::jsonb, now())
                """,
                ("e" * 64, "f" * 64),
            )
            admin.execute(
                """
                INSERT INTO connector_runtime.notion_single_operator_authorizations (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, authority_kind, resource_id,
                    principal_id, policy_version, observed_at, authorization_digest
                ) VALUES
                    ('tenant-policy', 'notion:policy', 'notion-policy', 1,
                     'pages', 'page-policy', 'operator-policy', 1, now(), %s),
                    ('tenant-other', 'notion:other', 'notion-other', 1,
                     'data_sources', 'data-source-other', 'operator-other', 1, now(), %s)
                """,
                ("3" * 64, "4" * 64),
            )
            admin.execute(
                """
                INSERT INTO connector_runtime.github_installation_authorities (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, authority_digest, authority_payload, recorded_at
                ) VALUES
                    ('tenant-policy', 'github:policy', 'github-policy', 1, %s, '{}'::jsonb, now()),
                    ('tenant-other', 'github:other', 'github-other', 1, %s, '{}'::jsonb, now())
                """,
                ("1" * 64, "2" * 64),
            )
            apply_database_access_policy(admin, roles)
            apply_database_access_policy(admin, roles)
        yield database_url, roles, passwords
    finally:
        with psycopg.connect(admin_url, autocommit=True) as admin:
            assert admin.execute(
                "SELECT oid FROM pg_database WHERE datname=%s", (database,)
            ).fetchone() == (owned_oid,)
            assert admin.execute(
                "SELECT count(*) FROM pg_stat_activity WHERE datid=%s", (owned_oid,)
            ).fetchone() == (0,)
            admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(database)))
            assert (
                admin.execute(
                    "SELECT oid FROM pg_database WHERE datname=%s", (database,)
                ).fetchone()
                is None
            )
            for role in roles.values():
                admin.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role)))


def _fails(connection: psycopg.Connection[tuple[object, ...]], statement: object) -> None:
    with pytest.raises(psycopg.Error), connection.transaction():
        connection.execute(statement)  # type: ignore[arg-type]


@pytest.mark.postgres
def test_deployment_database_roles_are_non_owner_and_fail_closed() -> None:
    with _disposable_database() as (database_url, roles, passwords):  # noqa: SIM117
        with psycopg.connect(database_url, autocommit=True) as admin:
            assert inspect_database_access_policy(admin, roles) == ()
            audience = admin.execute(
                "SELECT pg_get_expr(polqual,polrelid) FROM pg_policy "
                "WHERE polrelid='tool_execution.staff_questions'::regclass "
                "AND polname='fyralis_staff_question_access'"
            ).fetchone()[0]
            admin.execute(
                "ALTER POLICY fyralis_staff_question_access ON tool_execution.staff_questions USING (true)"
            )
            with pytest.raises(RuntimeError, match="audience policy differs"):
                apply_database_access_policy(admin, roles)
            assert admin.execute(
                "SELECT pg_get_expr(polqual,polrelid) FROM pg_policy "
                "WHERE polrelid='tool_execution.staff_questions'::regclass "
                "AND polname='fyralis_staff_question_access'"
            ).fetchone() == ("true",)
            admin.execute(
                sql.SQL(
                    "ALTER POLICY fyralis_staff_question_access ON tool_execution.staff_questions USING ({})"
                ).format(sql.SQL(audience))
            )
            apply_database_access_policy(admin, roles)
            assert inspect_database_access_policy(admin, roles) == ()

            revision_attribute_security = admin.execute(
                """
                SELECT relation.relrowsecurity, count(policy.policyname)
                FROM pg_class AS relation
                JOIN pg_namespace AS namespace ON namespace.oid = relation.relnamespace
                LEFT JOIN pg_policies AS policy
                  ON policy.schemaname = namespace.nspname
                 AND policy.tablename = relation.relname
                 AND policy.policyname = 'fyralis_tenant_isolation'
                WHERE namespace.nspname = 'evidence'
                  AND relation.relname = 'document_revision_attributes'
                GROUP BY relation.relrowsecurity
                """
            ).fetchone()
            assert revision_attribute_security == (True, 1)

            owners = {
                row[0]
                for row in admin.execute(
                    """
                    SELECT DISTINCT pg_get_userbyid(c.relowner)
                    FROM pg_class c
                    JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE n.nspname IN (
                        'connector_runtime', 'evidence', 'fyralis_migrations', 'memory',
                        'ingestion', 'objects', 'retrieval', 'semantic_runs',
                        'workflow_assimilation', 'workflow_reconciliation'
                    ) AND c.relkind IN ('r', 'S')
                    """
                ).fetchall()
            }
            assert owners == {roles["migrator"]}

            for role_name in roles.values():
                attributes = admin.execute(
                    """
                    SELECT rolinherit, rolsuper, rolcreatedb, rolcreaterole,
                           rolreplication, rolbypassrls
                    FROM pg_roles WHERE rolname = %s
                    """,
                    (role_name,),
                ).fetchone()
                assert attributes == (False, False, False, False, False, False)

            assert (
                admin.execute(
                    """
                    SELECT count(*)
                    FROM pg_attribute attribute
                    JOIN pg_class relation ON relation.oid = attribute.attrelid
                    JOIN pg_namespace namespace ON namespace.oid = relation.relnamespace
                    WHERE namespace.nspname = 'evidence' AND attribute.attacl IS NOT NULL
                    """
                ).fetchone()[0]
                == 0
            )
            assert (
                admin.execute(
                    """
                    SELECT count(*)
                    FROM pg_proc function
                    JOIN pg_namespace namespace ON namespace.oid = function.pronamespace,
                         LATERAL aclexplode(
                             COALESCE(function.proacl, acldefault('f', function.proowner))
                         ) acl
                    WHERE namespace.nspname = 'evidence' AND acl.grantee = 0
                    """
                ).fetchone()[0]
                == 0
            )

            with psycopg.connect(
                database_url,
                user=roles["evidence-coordinator"],
                password=passwords["evidence-coordinator"],
                autocommit=True,
            ) as coordinator:
                coordinator.execute(
                    "SELECT set_config('fyralis.tenant_id', 'tenant-policy', false)"
                )

                def coordinator_connect() -> psycopg.Connection[tuple[object, ...]]:
                    connection = psycopg.connect(
                        database_url,
                        user=roles["evidence-coordinator"],
                        password=passwords["evidence-coordinator"],
                    )
                    connection.execute(
                        "SELECT set_config('fyralis.tenant_id', 'tenant-policy', false)"
                    )
                    connection.commit()
                    return connection

                coordinator_ledger = EvidenceLedger(coordinator_connect)
                coordinator_ledger.append(
                    candidate(
                        TenantId("tenant-policy"),
                        "policy-source",
                        "item-1",
                        "revision-1",
                        order=1,
                    ),
                    "policy-command",
                    route_readiness_policy=RouteReadinessPolicy.SOURCE_INGESTION_V1,
                )
                coordinator.execute("SELECT count(*) FROM evidence.items").fetchone()
                coordinator.execute("SELECT count(*) FROM evidence.route_readiness").fetchone()
                coordinator.execute(
                    "SELECT count(*) FROM ingestion.normalized_delivery_receipts"
                ).fetchone()
                visible_authorities = coordinator.execute(
                    "SELECT count(*) FROM connector_runtime.jira_installation_authorities"
                ).fetchone()
                assert visible_authorities == (1,)
                visible_slack_authorities = coordinator.execute(
                    "SELECT count(*) FROM connector_runtime.slack_installation_authorities"
                ).fetchone()
                assert visible_slack_authorities == (1,)
                visible_notion_authorities = coordinator.execute(
                    "SELECT count(*) FROM connector_runtime.notion_installation_authorities"
                ).fetchone()
                assert visible_notion_authorities == (1,)
                visible_notion_operator_authorizations = coordinator.execute(
                    "SELECT count(*) FROM connector_runtime.notion_single_operator_authorizations"
                ).fetchone()
                assert visible_notion_operator_authorizations == (1,)
                visible_github_authorities = coordinator.execute(
                    "SELECT count(*) FROM connector_runtime.github_installation_authorities"
                ).fetchone()
                assert visible_github_authorities == (1,)
                _fails(coordinator, "UPDATE evidence.route_readiness SET current_decision = NULL")
                _fails(coordinator, "SELECT * FROM memory.propositions")
                _fails(coordinator, "SELECT * FROM retrieval.code_chunks")

            def notion_connect() -> psycopg.Connection[tuple[object, ...]]:
                connection = psycopg.connect(
                    database_url,
                    user=roles["notion-aggregate"],
                    password=passwords["notion-aggregate"],
                )
                connection.execute("SELECT set_config('fyralis.tenant_id', 'tenant-policy', false)")
                connection.commit()
                return connection

            notion_ledger = EvidenceLedger(notion_connect)
            notion_ledger.register_source(
                source_descriptor(TenantId("tenant-policy"), "notion:policy")
            )
            registered = ObjectRegistry(notion_connect, notion_ledger).register(
                RegisterObjectRequest(
                    tenant_id=TenantId("tenant-policy"),
                    kind=ObjectKind.DOCUMENT,
                    canonical_name="Policy page",
                    source_reference=SourceReferenceInput(
                        source_instance_id="notion:policy",
                        namespace="notion.page",
                        value="page-policy",
                    ),
                ),
                "notion-policy-register-page",
            )
            assert registered.object.canonical_name == "Policy page"
            with notion_connect() as notion:
                assert notion.execute(
                    "SELECT count(*) FROM connector_runtime.ingestion_installations"
                ).fetchone() == (4,)
                assert notion.execute(
                    "SELECT count(*) FROM connector_runtime.notion_installation_authorities"
                ).fetchone() == (1,)
                assert notion.execute(
                    "SELECT count(*) FROM connector_runtime.notion_single_operator_authorizations"
                ).fetchone() == (1,)
                notion.execute("SELECT count(*) FROM connector_runtime.raw_capture_attempts")
                _fails(notion, "SELECT * FROM connector_runtime.jira_installation_authorities")
                _fails(notion, "SELECT * FROM memory.propositions")
                _fails(notion, "SELECT * FROM retrieval.code_chunks")
                _fails(notion, "UPDATE connector_runtime.ingestion_installations SET paused = true")
                _fails(notion, "DELETE FROM evidence.source_descriptors")

            with psycopg.connect(
                database_url,
                user=roles["grafana-runtime"],
                password=passwords["grafana-runtime"],
                autocommit=True,
            ) as connector:
                connector.execute("SELECT set_config('fyralis.tenant_id', 'tenant-policy', false)")
                connector.execute(
                    """
                    INSERT INTO connector_runtime.ingestion_installations (
                        tenant_id, source_instance_id, connector_installation_id,
                        installation_generation, source_type, authority_digest,
                        credential_reference, enabled, max_concurrent_leases, updated_at
                    ) VALUES (
                        'tenant-policy', 'grafana:policy', 'grafana-policy', 1, 'grafana',
                        %s, 'secret://grafana/policy', true, 2, now()
                    )
                    """,
                    ("a" * 64,),
                )
                assert (
                    connector.execute(
                        "SELECT source_type FROM connector_runtime.ingestion_installations "
                        "WHERE source_instance_id = 'grafana:policy'"
                    ).fetchone()[0]
                    == "grafana"
                )
                _fails(connector, "SELECT * FROM evidence.items")
                _fails(connector, "SELECT * FROM memory.propositions")
                _fails(connector, "SELECT * FROM retrieval.code_chunks")
                _fails(connector, "SELECT * FROM connector_runtime.current_gmail_mailbox_state")
                _fails(
                    connector,
                    "SELECT * FROM connector_runtime.jira_installation_authorities",
                )
                _fails(
                    connector,
                    "SELECT * FROM connector_runtime.slack_installation_authorities",
                )
                _fails(
                    connector,
                    "SELECT * FROM connector_runtime.notion_installation_authorities",
                )
                _fails(
                    connector,
                    "SELECT * FROM connector_runtime.notion_single_operator_authorizations",
                )
                _fails(
                    connector,
                    "SELECT * FROM connector_runtime.github_installation_authorities",
                )

            for principal in ("identity-repair-redrive",):
                with psycopg.connect(
                    database_url,
                    user=roles[principal],
                    password=passwords[principal],
                    autocommit=True,
                ) as connection:
                    assert (
                        connection.execute("SELECT current_user").fetchone()[0] == roles[principal]
                    )
                    assert connection.execute("SHOW search_path").fetchone()[0] == "pg_catalog"
                    connection.execute("SELECT count(*) FROM evidence.items").fetchone()
                    connection.execute("SELECT count(*) FROM evidence.route_readiness").fetchone()
                    connection.execute(
                        "SELECT count(*) FROM ingestion.scope_authorization_heads"
                    ).fetchone()
                    _fails(connection, "SELECT * FROM memory.propositions")
                    _fails(
                        connection,
                        sql.SQL("SET ROLE {}").format(sql.Identifier(roles["migrator"])),
                    )

            with psycopg.connect(
                database_url,
                user=roles["code-index"],
                password=passwords["code-index"],
                autocommit=True,
            ) as code:
                assert code.execute("SHOW search_path").fetchone()[0] == "pg_catalog, public"
                assert code.execute(
                    "SELECT has_schema_privilege(current_user, 'public', 'CREATE')"
                ).fetchone() == (False,)
                code.execute("SELECT set_config('fyralis.tenant_id', 'tenant-policy', false)")
                vector = "[" + ",".join(["1"] * 768) + "]"
                code.execute(
                    """INSERT INTO retrieval.code_embedding_cache
                       (tenant_id, embedding_model_digest, input_digest, dimensions,
                        embedding, created_at)
                       VALUES ('tenant-policy', %s, %s, 768, %s::public.vector, now())""",
                    ("a" * 64, "b" * 64, vector),
                )
                assert code.execute(
                    """SELECT embedding OPERATOR(public.<=>) %s::public.vector
                       FROM retrieval.code_embedding_cache WHERE tenant_id='tenant-policy'""",
                    (vector,),
                ).fetchone()[0] == pytest.approx(0.0)
                _fails(code, "CREATE TABLE public.unapproved_code_table (value integer)")
                assert code.execute(
                    "SELECT has_function_privilege(current_user, "
                    "'evidence.current_native_source_authority_valid(text,text)', 'EXECUTE')"
                ).fetchone() == (True,)
                assert code.execute(
                    "SELECT has_function_privilege(current_user, "
                    "'evidence.current_grounding_evidence_visible(text,text,text,text[])', "
                    "'EXECUTE')"
                ).fetchone() == (False,)

            # Inspect must detect exact-function drift, and applying the same approved
            # policy must correct it without granting every function in the schema.
            admin.execute(
                sql.SQL(
                    "REVOKE EXECUTE ON FUNCTION "
                    "evidence.current_native_source_authority_valid(text,text) FROM {}"
                ).format(sql.Identifier(roles["code-index"]))
            )
            assert any(
                "code-index function privilege mismatch: "
                "evidence.current_native_source_authority_valid EXECUTE" in violation
                for violation in inspect_database_access_policy(admin, roles)
            )
            apply_database_access_policy(admin, roles)
            assert inspect_database_access_policy(admin, roles) == ()

            with psycopg.connect(
                database_url,
                user=roles["source-runtime"],
                password=passwords["source-runtime"],
                autocommit=True,
            ) as status_reader:
                for table in (
                    "code_index_jobs",
                    "code_index_generations",
                    "code_repository_heads",
                    "github_code_acquisitions",
                    "github_code_requests",
                ):
                    status_reader.execute(f"SELECT count(*) FROM retrieval.{table}").fetchone()
                _fails(status_reader, "SELECT * FROM retrieval.code_chunks")
                _fails(status_reader, "DELETE FROM retrieval.code_index_jobs")

                from fyralis.app.database_access import bind_tenant_session
                from fyralis.app.github_installation_authority import (
                    PostgresGitHubInstallationAuthorityStore,
                )
                from fyralis.connectors.runtime import PostgresAcquisitionState
                from tests.app.test_github_installation_authority_store import (
                    NOW,
                    _assertion,
                    _installation,
                )
                from tests.connectors.test_github_acquisition_runtime import authority

                def github_connect():
                    c = psycopg.connect(
                        database_url,
                        user=roles["source-runtime"],
                        password=passwords["source-runtime"],
                    )
                    bind_tenant_session(c, "tenant-policy")
                    return c

                value = authority().model_copy(update={"tenant_id": "tenant-policy"})
                PostgresAcquisitionState(github_connect).register_installation(
                    _installation(value), now=NOW
                )
                PostgresGitHubInstallationAuthorityStore(github_connect).record(
                    value, recorded_at=NOW
                )
                restarted = PostgresGitHubInstallationAuthorityStore(github_connect)
                assert restarted.load(_assertion(value)) == value
                _fails(
                    status_reader,
                    "UPDATE connector_runtime.github_installation_authorities "
                    "SET authority_digest=authority_digest",
                )

            with psycopg.connect(
                database_url,
                user=roles["backup"],
                password=passwords["backup"],
                autocommit=True,
            ) as backup:
                backup.execute("SELECT count(*) FROM evidence.items").fetchone()
                backup.execute(
                    "SELECT count(*) FROM fyralis_migrations.applied_migrations"
                ).fetchone()
                backup.execute("SELECT count(*) FROM retrieval.code_chunks").fetchone()
                _fails(
                    backup,
                    "INSERT INTO evidence.tenant_sequences (tenant_id) VALUES ('forbidden')",
                )
                _fails(backup, "CREATE TEMP TABLE forbidden_backup(value integer)")
                _fails(
                    backup,
                    sql.SQL("SET ROLE {}").format(sql.Identifier(roles["migrator"])),
                )

            for principal in ("assimilation", "reconciliation"):
                with psycopg.connect(
                    database_url,
                    user=roles[principal],
                    password=passwords[principal],
                    autocommit=True,
                ) as connection:
                    connection.execute("SELECT count(*) FROM evidence.items").fetchone()
                    function_oids = [
                        row[0]
                        for row in connection.execute(
                            """
                            SELECT function.oid
                            FROM pg_proc function
                            JOIN pg_namespace namespace ON namespace.oid = function.pronamespace
                            WHERE namespace.nspname = 'evidence'
                            ORDER BY function.proname
                            """
                        ).fetchall()
                    ]
                    assert function_oids
                    assert all(
                        connection.execute(
                            "SELECT has_function_privilege(%s::oid, 'EXECUTE')", (function_oid,)
                        ).fetchone()[0]
                        for function_oid in function_oids
                    )
                    _fails(connection, "SELECT * FROM fyralis_migrations.applied_migrations")
                    _fails(connection, "CREATE SCHEMA forbidden_runtime")
                    _fails(connection, "CREATE TEMP TABLE forbidden_runtime(value integer)")
                    _fails(connection, "ALTER TABLE evidence.items ADD COLUMN forbidden integer")
                    _fails(connection, "CREATE EXTENSION IF NOT EXISTS hstore")
                    _fails(
                        connection,
                        sql.SQL("SET ROLE {}").format(sql.Identifier(roles["migrator"])),
                    )
                    _fails(connection, "SELECT * FROM retrieval.code_chunks")

            outside_role = f"fyralis_outside_{uuid.uuid4().hex[:12]}"
            admin.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(outside_role)))
            try:
                admin.execute(
                    sql.SQL("GRANT SELECT ON evidence.items TO {}").format(
                        sql.Identifier(outside_role)
                    )
                )
                assert any(
                    "unapproved grantee" in violation
                    for violation in inspect_database_access_policy(admin, roles)
                )
                with pytest.raises(RuntimeError, match="unapproved grantee"):
                    apply_database_access_policy(admin, roles)
                admin.execute(
                    sql.SQL("REVOKE SELECT ON evidence.items FROM {}").format(
                        sql.Identifier(outside_role)
                    )
                )

                admin.execute(
                    sql.SQL("GRANT {} TO {}").format(
                        sql.Identifier(roles["backup"]), sql.Identifier(outside_role)
                    )
                )
                assert any(
                    "memberships" in violation
                    for violation in inspect_database_access_policy(admin, roles)
                )
                with pytest.raises(RuntimeError, match="memberships"):
                    apply_database_access_policy(admin, roles)
                admin.execute(
                    sql.SQL("REVOKE {} FROM {}").format(
                        sql.Identifier(roles["backup"]), sql.Identifier(outside_role)
                    )
                )
                admin.execute(
                    sql.SQL("GRANT {} TO {}").format(
                        sql.Identifier(outside_role), sql.Identifier(roles["backup"])
                    )
                )
                assert any(
                    "memberships" in violation
                    for violation in inspect_database_access_policy(admin, roles)
                )
            finally:
                admin.execute(
                    sql.SQL("REVOKE {} FROM {}").format(
                        sql.Identifier(outside_role), sql.Identifier(roles["backup"])
                    )
                )
                admin.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(outside_role)))
                admin.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(outside_role)))

            default_grant = sql.SQL(
                "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA evidence "
                "GRANT DELETE ON TABLES TO {}"
            ).format(
                sql.Identifier(roles["migrator"]),
                sql.Identifier(roles["assimilation"]),
            )
            default_revoke = sql.SQL(
                "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA evidence "
                "REVOKE DELETE ON TABLES FROM {}"
            ).format(
                sql.Identifier(roles["migrator"]),
                sql.Identifier(roles["assimilation"]),
            )
            admin.execute(default_grant)
            try:
                assert any(
                    "default privileges" in violation
                    for violation in inspect_database_access_policy(admin, roles)
                )
                with pytest.raises(RuntimeError, match="default privileges"):
                    apply_database_access_policy(admin, roles)
            finally:
                admin.execute(default_revoke)

            legacy_schema = f"legacy_{uuid.uuid4().hex[:12]}"
            admin.execute(
                sql.SQL("CREATE SCHEMA {} AUTHORIZATION {}").format(
                    sql.Identifier(legacy_schema),
                    sql.Identifier(roles["migrator"]),
                )
            )
            assert any(
                "unapproved application schema" in violation
                for violation in inspect_database_access_policy(admin, roles)
            )
            with pytest.raises(RuntimeError, match="unapproved application schema"):
                apply_database_access_policy(admin, roles)


@pytest.mark.postgres
def test_database_access_inventory_rejects_unexpected_views_and_functions() -> None:
    with _disposable_database() as (database_url, roles, _passwords):  # noqa: SIM117
        with psycopg.connect(database_url, autocommit=True) as admin:
            admin.execute(sql.SQL("SET ROLE {}").format(sql.Identifier(roles["migrator"])))
            admin.execute("CREATE VIEW evidence.unreviewed_view AS SELECT 1 AS value")
            admin.execute(
                "CREATE FUNCTION evidence.unreviewed_function() RETURNS integer "
                "LANGUAGE sql IMMUTABLE AS 'SELECT 1'"
            )
            admin.execute("RESET ROLE")

            violations = inspect_database_access_policy(admin, roles)

            assert any("object inventory is unapproved" in value for value in violations)
            assert any("function inventory is unapproved" in value for value in violations)
            with pytest.raises(RuntimeError, match="inventory is unapproved"):
                apply_database_access_policy(admin, roles)


@pytest.mark.postgres
def test_applied_migration_history_rejects_conflicts_unknown_rows_and_holes() -> None:
    with _disposable_database() as (database_url, _roles, _passwords):  # noqa: SIM117
        with psycopg.connect(database_url, autocommit=True) as admin:
            original = admin.execute(
                """
                SELECT checksum, applied_at
                FROM fyralis_migrations.applied_migrations
                WHERE component = 'evidence' AND migration_id = 'evidence/001_schema.sql'
                """
            ).fetchone()
            assert original is not None

            admin.execute(
                """
                UPDATE fyralis_migrations.applied_migrations SET checksum = %s
                WHERE component = 'evidence' AND migration_id = 'evidence/001_schema.sql'
                """,
                ("0" * 64,),
            )
            with pytest.raises(RuntimeError, match="changed applied migrations"):
                apply_migrations(admin)
            admin.execute(
                """
                UPDATE fyralis_migrations.applied_migrations SET checksum = %s
                WHERE component = 'evidence' AND migration_id = 'evidence/001_schema.sql'
                """,
                (original[0],),
            )

            admin.execute(
                """
                INSERT INTO fyralis_migrations.applied_migrations
                    (component, migration_id, checksum)
                VALUES ('evidence', 'evidence/999_unknown.sql', %s)
                """,
                ("1" * 64,),
            )
            with pytest.raises(RuntimeError, match="unknown applied migrations"):
                apply_migrations(admin)
            admin.execute(
                """
                DELETE FROM fyralis_migrations.applied_migrations
                WHERE component = 'evidence' AND migration_id = 'evidence/999_unknown.sql'
                """
            )

            admin.execute(
                """
                DELETE FROM fyralis_migrations.applied_migrations
                WHERE component = 'evidence' AND migration_id = 'evidence/001_schema.sql'
                """
            )
            with pytest.raises(RuntimeError, match="artifact-order prefix"):
                apply_migrations(admin)
