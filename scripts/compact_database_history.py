#!/usr/bin/env python3
"""Rewrite one bounded batch of historical payloads for one tenant.

When a non-equivalent row fills a batch, use the returned *_after key to continue its
scan without changing that row. Omit the key on a later sweep to revisit released locks.
"""

import argparse
import json

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.answering.goal_gap_store import gap_principal_digest
from fyralis.answering.goal_next_store import PostgresGoalNextStore, _pack_frozen, _pack_release
from fyralis.app.learning_receipts import compact_learning_result
from fyralis.app.workflow_authoring_store import (
    _EVENTS_WITH_ORIGIN,
    _ORIGIN_FIELDS,
    _ORIGIN_PROJECTION,
    PostgresWorkflowAuthoringStore,
    _compact_authoring_event,
)
from fyralis.execution import PostgresWorkStore, WorkFrame
from fyralis.semantic_loop.state_discovery import expire_discovery_results


def compact_history(
    connection,
    tenant_id: str,
    *,
    limit: int = 100,
    goal_next_after: str = "",
    learning_job_after: str = "",
) -> dict[str, int | str]:
    """Rewrite a tenant batch, returning resume keys for scans that skipped unchanged rows."""
    if not tenant_id or not 1 <= limit <= 1000:
        raise ValueError("Specify a tenant and a batch size from 1 to 1000")
    counts: dict[str, int] = {}
    resume: dict[str, str] = {}
    with connection.transaction(), connection.cursor(row_factory=dict_row) as cur:
        params = (tenant_id, limit)
        counts["expired_discoveries"] = expire_discovery_results(connection, *params)
        counts["method_events"] = 0
        repeated = " OR ".join(
            f"(e.event_json->'{k}')::text=(o.event_json->'{k}')::text" for k in _ORIGIN_FIELDS
        )
        for row in cur.execute(
            f"SELECT e.ctid,e.event_json,{_ORIGIN_PROJECTION} AS origin"
            + _EVENTS_WITH_ORIGIN
            + " WHERE e.tenant_id=%s AND e.revision>1 AND NOT e.event_json ? 'origin_fields_digest'"
            + f" AND ({repeated}) ORDER BY e.principal_id,e.authoring_id,e.revision"
            " LIMIT %s FOR UPDATE OF e SKIP LOCKED",
            params,
        ).fetchall():
            event = row["event_json"]
            origin = row["origin"]
            compact = _compact_authoring_event(event, origin)
            if compact == event:
                continue
            if PostgresWorkflowAuthoringStore._decode((compact, origin)) != (
                PostgresWorkflowAuthoringStore._decode((event, None))
            ):
                raise ValueError("Method event would decode differently after compaction")
            counts["method_events"] += cur.execute(
                "UPDATE tool_execution.workflow_authoring_events SET event_json=%s WHERE ctid=%s",
                (Jsonb(compact), row["ctid"]),
            ).rowcount

        for table, column, extra_columns, order in (
            ("work_events", "frame_json", "", "version"),
            ("work_commands", "result_json", ",intent_json", "command_id"),
        ):
            counts[table] = 0
            for row in cur.execute(
                f"SELECT ctid,{column}{extra_columns} FROM tool_execution.{table} "
                f"WHERE tenant_id=%s AND {column}::jsonb ? 'request' "
                f"AND NOT {column}::jsonb ? 'approval_format' "
                f"ORDER BY principal_id,work_id,{order} LIMIT %s FOR UPDATE SKIP LOCKED",
                params,
            ).fetchall():
                if table == "work_events":
                    facts = PostgresWorkStore.read_event_facts(row[column])
                    compact = facts.model_dump_json(exclude_none=True)
                    if PostgresWorkStore.read_event_facts(compact) != facts:
                        raise ValueError("Work event would decode differently after compaction")
                else:
                    frame = WorkFrame.model_validate_json(row[column])
                    kind = json.loads(row["intent_json"])["kind"]
                    compact = PostgresWorkStore.command_result(frame, kind)
                    if kind == "native_decision" and frame.pending is not None:
                        approval = PostgresWorkStore.read_approval_basis(compact).model_dump(
                            exclude={"approval_format"}
                        )
                        if approval != frame.model_dump(include=set(approval)):
                            raise ValueError(
                                "Work approval would decode differently after compaction"
                            )
                counts[table] += cur.execute(
                    f"UPDATE tool_execution.{table} SET {column}=%s WHERE ctid=%s",
                    (compact, row["ctid"]),
                ).rowcount

        counts["goal_next"] = counts["goal_next_scope_mismatches"] = 0
        next_rows = cur.execute(
            """
            SELECT n.ctid,n.*,a.record AS gap_record,v.principal_digest
            FROM semantic_runs.goal_next_runs n
            JOIN semantic_runs.goal_gap_assessments a ON a.tenant_id=n.tenant_id
              AND a.assessment_id=n.frozen#>>'{command,expected_gap_assessment_id}'
            JOIN semantic_runs.goal_gap_views v ON v.tenant_id=a.tenant_id AND v.view_id=a.view_id
            WHERE n.tenant_id=%s AND n.run_id>%s
              AND (n.frozen ? 'gap' OR n.released ? 'frozen')
              AND (a.record=n.frozen->'gap' OR n.frozen ? 'gap_digest')
            ORDER BY n.run_id LIMIT %s FOR UPDATE OF n SKIP LOCKED
            """,
            (tenant_id, goal_next_after, limit),
        ).fetchall()
        for row in next_rows:
            frozen = PostgresGoalNextStore.frozen(row)
            principal = frozen.question.principal
            if (
                str(principal.tenant_id) != tenant_id
                or str(principal.principal_id) != row["principal_id"]
                or gap_principal_digest(principal) != row["principal_digest"]
            ):
                counts["goal_next_scope_mismatches"] += 1
                continue
            released = None if row["released"] is None else PostgresGoalNextStore.released(row)
            compact = row | {
                "frozen": _pack_frozen(frozen),
                "released": None if released is None else _pack_release(released),
            }
            if PostgresGoalNextStore.frozen(compact) != frozen or (
                released is not None and PostgresGoalNextStore.released(compact) != released
            ):
                raise ValueError("Goal Next would decode differently after compaction")
            counts["goal_next"] += cur.execute(
                "UPDATE semantic_runs.goal_next_runs SET frozen=%s,released=%s WHERE ctid=%s",
                (
                    Jsonb(compact["frozen"]),
                    None if released is None else Jsonb(compact["released"]),
                    row["ctid"],
                ),
            ).rowcount

        if (goal_next_after or counts["goal_next_scope_mismatches"]) and len(next_rows) == limit:
            resume["goal_next_after"] = next_rows[-1]["run_id"]

        counts["learning_jobs"] = counts["learning_jobs_unchanged"] = 0
        learning_rows = cur.execute(
            """
            SELECT ctid,job_id,result,recovery_history FROM semantic_runs.background_learning_jobs
            WHERE tenant_id=%s AND job_id>%s
              AND jsonb_path_exists(jsonb_build_array(result,recovery_history),
              '$.** ? (@.passes.type() == "array" && !(exists(@.result_format))
                && (exists(@.frontier) || exists(@.learning_pass) || exists(@.seed_outcomes)))')
            ORDER BY job_id LIMIT %s FOR UPDATE SKIP LOCKED
            """,
            (tenant_id, learning_job_after, limit),
        ).fetchall()
        for row in learning_rows:
            result = compact_learning_result(row["result"])
            history = [compact_learning_result(item) for item in row["recovery_history"]]
            if result == row["result"] and history == row["recovery_history"]:
                counts["learning_jobs_unchanged"] += 1
                continue
            counts["learning_jobs"] += cur.execute(
                "UPDATE semantic_runs.background_learning_jobs SET result=%s,recovery_history=%s "
                "WHERE ctid=%s",
                (None if result is None else Jsonb(result), Jsonb(history), row["ctid"]),
            ).rowcount

        if (learning_job_after or counts["learning_jobs_unchanged"]) and len(
            learning_rows
        ) == limit:
            resume["learning_job_after"] = learning_rows[-1]["job_id"]

        counts["person_views"] = cur.execute(
            """
            WITH saved AS (
                SELECT ctid FROM semantic_runs.person_goal_views WHERE tenant_id=%s
                AND status='completed' AND record IS NOT NULL AND result IS NOT NULL
                ORDER BY view_id LIMIT %s FOR UPDATE SKIP LOCKED
            ) UPDATE semantic_runs.person_goal_views v SET result=NULL FROM saved
              WHERE v.ctid=saved.ctid
            """,
            params,
        ).rowcount
        counts["reconciliation_admissions"] = cur.execute(
            """
            WITH saved AS (
                SELECT a.ctid,jsonb_build_object('admission_attempt',r.attempt_number,
                  'generation',a.generation) AS reference
                FROM workflow_reconciliation.admissions a
                JOIN workflow_reconciliation.admission_attempts r
                  USING (tenant_id,scope_id,generation)
                WHERE a.tenant_id=%s AND a.status IN ('settled','failed') AND r.status=a.status
                  AND r.attempt_number=a.current_attempt AND r.outcome=a.last_outcome
                ORDER BY a.scope_id,a.generation LIMIT %s FOR UPDATE OF a SKIP LOCKED
            ) UPDATE workflow_reconciliation.admissions a SET last_outcome=saved.reference
              FROM saved WHERE a.ctid=saved.ctid
            """,
            params,
        ).rowcount
        counts["reconciliation_targets"] = cur.execute(
            """
            WITH saved AS (
                SELECT t.ctid,CASE WHEN r.attempt_number IS NOT NULL
                    THEN jsonb_build_object('target_attempt',r.attempt_number)
                    ELSE jsonb_build_object('admission_attempt',s.attempt_number,
                      'generation',s.generation) END AS reference
                FROM workflow_reconciliation.targets t
                LEFT JOIN workflow_reconciliation.attempts r
                  ON r.tenant_id=t.tenant_id AND r.scope_id=t.scope_id
                 AND r.impact_root_id=t.impact_root_id AND r.status=t.status
                 AND r.generation=t.required_generation AND r.attempt_number=t.current_attempt
                 AND r.outcome=t.last_outcome
                LEFT JOIN workflow_reconciliation.admissions a
                  ON a.tenant_id=t.tenant_id AND a.scope_id=t.scope_id
                 AND a.generation=t.required_generation AND a.status=t.status
                LEFT JOIN workflow_reconciliation.admission_attempts s
                  ON s.tenant_id=a.tenant_id AND s.scope_id=a.scope_id AND s.generation=a.generation
                 AND s.attempt_number=a.current_attempt AND s.status=a.status
                 AND s.outcome=t.last_outcome
                WHERE t.tenant_id=%s AND t.status IN ('settled','failed')
                  AND (r.attempt_number IS NULL) <> (s.attempt_number IS NULL)
                ORDER BY t.scope_id,t.impact_root_id LIMIT %s FOR UPDATE OF t SKIP LOCKED
            ) UPDATE workflow_reconciliation.targets t SET last_outcome=saved.reference
              FROM saved WHERE t.ctid=saved.ctid
            """,
            params,
        ).rowcount
    return counts | resume


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, help="Explicit PostgreSQL connection string")
    parser.add_argument("--tenant", required=True)
    parser.add_argument("--limit", type=int, default=100, help="Maximum rows per payload type")
    parser.add_argument("--goal-next-after", default="", help="Resume after this Goal Next run ID")
    parser.add_argument(
        "--learning-job-after", default="", help="Resume after this Learning job ID"
    )
    args = parser.parse_args()
    with psycopg.connect(args.database) as connection:
        counts = compact_history(
            connection,
            args.tenant,
            limit=args.limit,
            goal_next_after=args.goal_next_after,
            learning_job_after=args.learning_job_after,
        )
    print(json.dumps(counts, sort_keys=True))


if __name__ == "__main__":
    main()
