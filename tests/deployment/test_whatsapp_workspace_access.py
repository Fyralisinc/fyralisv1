"""New transport receipt inventory preserves managed role and forced-RLS boundaries."""

from uuid import uuid4

import psycopg
from psycopg import sql

from tests.app.test_whatsapp_workspace_outcomes import decisions, linked, outcome_worker
from tests.deployment.test_database_access_postgres import _disposable_database, _fails
from tests.execution.test_runner import frame
from tests.execution.test_work import service
from tests.tools.test_dispatch import P


def test_outcome_receipt_is_tenant_scoped_backup_readable_and_not_runtime_writable():
    with _disposable_database() as (database_url, roles, passwords):

        def connect():
            return psycopg.connect(database_url)

        work, _, _ = service(connect, decisions())
        work.submit(P, frame(command_id="managed-role-outcome").request)
        work.tick(P, "managed-role-outcome")
        work.tick(P, "managed-role-outcome")
        links, _, publisher = linked(connect, "managed-role-outcome")
        assert outcome_worker(links, work, publisher).run_once() == 1
        with connect() as owner:
            assert owner.execute(
                "SELECT relrowsecurity,relforcerowsecurity FROM pg_class "
                "WHERE oid='connector_runtime.whatsapp_workspace_outcomes'::regclass"
            ).fetchone() == (True, True)
        with psycopg.connect(
            database_url, user=roles["backup"], password=passwords["backup"], autocommit=True
        ) as backup:
            assert backup.execute(
                "SELECT rolsuper,rolbypassrls FROM pg_roles WHERE rolname=current_user"
            ).fetchone() == (False, False)
            assert backup.execute("SELECT current_user").fetchone() == (roles["backup"],)
            assert backup.execute(
                "SELECT count(*) FROM connector_runtime.whatsapp_workspace_outcomes"
            ).fetchone() == (1,)
            backup.execute("SELECT set_config('fyralis.tenant_id',%s,false)", (str(P.tenant_id),))
            assert backup.execute(
                "SELECT count(*) FROM connector_runtime.whatsapp_workspace_outcomes"
            ).fetchone() == (1,)
            backup.execute("SELECT set_config('fyralis.tenant_id','other-tenant',false)")
            assert backup.execute(
                "SELECT count(*) FROM connector_runtime.whatsapp_workspace_outcomes"
            ).fetchone() == (1,)
            _fails(
                backup,
                "UPDATE connector_runtime.whatsapp_workspace_outcomes SET suppression_reason='forbidden'",
            )
        # Backup has complete SELECT visibility; ordinary readers retain the exact tenant fence.
        reader = "outcome_tenant_reader_" + uuid4().hex[:12]
        with connect() as owner, owner.transaction(force_rollback=True):
            owner.execute(
                sql.SQL("CREATE ROLE {} NOLOGIN NOBYPASSRLS").format(sql.Identifier(reader))
            )
            owner.execute(
                sql.SQL("GRANT USAGE ON SCHEMA connector_runtime TO {}").format(
                    sql.Identifier(reader)
                )
            )
            owner.execute(
                sql.SQL(
                    "GRANT SELECT ON connector_runtime.whatsapp_workspace_outcomes TO {}"
                ).format(sql.Identifier(reader))
            )
            owner.execute(sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(reader)))
            owner.execute("SELECT set_config('fyralis.tenant_id','',true)")
            assert owner.execute(
                "SELECT count(*) FROM connector_runtime.whatsapp_workspace_outcomes"
            ).fetchone() == (0,)
            owner.execute("SELECT set_config('fyralis.tenant_id',%s,true)", (str(P.tenant_id),))
            assert owner.execute(
                "SELECT count(*) FROM connector_runtime.whatsapp_workspace_outcomes"
            ).fetchone() == (1,)
            owner.execute("SELECT set_config('fyralis.tenant_id','other-tenant',true)")
            assert owner.execute(
                "SELECT count(*) FROM connector_runtime.whatsapp_workspace_outcomes"
            ).fetchone() == (0,)
        with connect() as owner:
            assert (
                owner.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (reader,)).fetchone()
                is None
            )
        for principal in ("source-runtime", "evidence-coordinator"):
            with psycopg.connect(
                database_url, user=roles[principal], password=passwords[principal], autocommit=True
            ) as runtime:
                _fails(
                    runtime,
                    "UPDATE connector_runtime.whatsapp_workspace_outcomes SET suppression_reason='forbidden'",
                )
