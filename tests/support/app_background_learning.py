"""Shared scenario builders; contains no test cases."""

from psycopg.types.json import Jsonb

from fyralis.workflows.batch_store import _digest


def _batches(connect, principal, start, end):
    """Committed scheduling receipts; semantic behavior uses the real State fixture."""
    with connect() as c:
        for n in range(start, end + 1):
            c.execute(
                """INSERT INTO workflow_assimilation.batches
                   (tenant_id,batch_id,workflow_id,policy_id,target_size,member_digest,
                    principal_digest,config_digest,status,current_attempt,semantic_run_id,
                    terminal_outcome,created_at,updated_at,completed_at)
                   VALUES (%s,%s,%s,'fixed-count',20,%s,%s,%s,'complete',1,%s,%s,
                           now(),now(),now())""",
                (
                    str(principal.tenant_id),
                    f"batch-{n}",
                    f"workflow-{n}",
                    "a" * 64,
                    _digest(principal),
                    "b" * 64,
                    f"semantic-{n}",
                    Jsonb({"disposition": "completed"}),
                ),
            )
