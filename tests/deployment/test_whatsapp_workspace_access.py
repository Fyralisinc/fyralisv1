"""New transport receipt inventory preserves managed role and forced-RLS boundaries."""

import psycopg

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
                "SELECT count(*) FROM connector_runtime.whatsapp_workspace_outcomes"
            ).fetchone() == (0,)
            backup.execute("SELECT set_config('fyralis.tenant_id',%s,false)", (str(P.tenant_id),))
            assert backup.execute(
                "SELECT count(*) FROM connector_runtime.whatsapp_workspace_outcomes"
            ).fetchone() == (1,)
            backup.execute("SELECT set_config('fyralis.tenant_id','other-tenant',false)")
            assert backup.execute(
                "SELECT count(*) FROM connector_runtime.whatsapp_workspace_outcomes"
            ).fetchone() == (0,)
            _fails(
                backup,
                "UPDATE connector_runtime.whatsapp_workspace_outcomes SET suppression_reason='forbidden'",
            )
        for principal in ("source-runtime", "evidence-coordinator"):
            with psycopg.connect(
                database_url, user=roles[principal], password=passwords[principal], autocommit=True
            ) as runtime:
                _fails(
                    runtime,
                    "UPDATE connector_runtime.whatsapp_workspace_outcomes SET suppression_reason='forbidden'",
                )
