"""Replay one saved proposal in a new local DB clone, with all inference forbidden.

The source DB is read only. Clones and reports are retained, including failures.
This verifies mechanical admission/recovery, not the meaning of model answers.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import time
import uuid
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.app import compose_runtime
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import EvidenceId, PrincipalContext
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import RunCapability, SemanticExecutionConfig


class InferenceForbidden(CodexCliProvider):
    def __init__(self):
        self.attempted_calls = 0
        super().__init__(CodexCliConfig(), runner=self._forbid)

    def _forbid(self, *args, **kwargs):
        self.attempted_calls += 1
        raise RuntimeError("provider-free gate requires inference; no call was made")

    propose_atomic_joint_batch = _forbid
    review_atomic_joint_proposal = _forbid
    _run_structured_stage = _forbid


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def checkpoint(database, batch_id):
    with psycopg.connect(dbname=database, row_factory=dict_row) as connection:
        connection.execute("SET TRANSACTION READ ONLY")
        row = connection.execute(
            "SELECT s.*, to_jsonb(b) AS batch, to_jsonb(a) AS attempt "
            "FROM workflow_assimilation.shared_identity_sessions s "
            "JOIN workflow_assimilation.batches b USING(tenant_id,batch_id) "
            "JOIN workflow_assimilation.batch_attempts a USING(tenant_id,batch_id) "
            "WHERE s.batch_id=%s AND a.attempt_number=b.current_attempt",
            (batch_id,),
        ).fetchall()
        if len(row) != 1:
            raise ValueError("batch must identify exactly one saved session")
        return row[0]


def publication(connection, tenant):
    rows = connection.execute(
        "SELECT event_id,status FROM evidence.route_outbox WHERE tenant_id=%s ORDER BY event_id",
        (str(tenant),),
    ).fetchall()
    return dict(rows)


def effects(connection):
    return {
        table: connection.execute(
            sql.SQL("SELECT count(*) FROM {}").format(sql.SQL(table))
        ).fetchone()[0]
        for table in (
            "objects.objects",
            "objects.identity_runs",
            "semantic_runs.object_local_state_entry_versions",
            "semantic_runs.goal_versions",
            "semantic_runs.investigations",
        )
    }


def verify(source_database, batch_id, output, *, revalidate_rejected=False):
    output.mkdir(parents=True, exist_ok=False)
    saved = checkpoint(source_database, batch_id)
    draft = saved["recovery_json"].get("state_draft") or {}
    status = draft.get("atomic_joint_status")
    if not draft.get("proposal") or status not in {"candidate", "rejected"}:
        raise ValueError("an uncommitted atomic proposal is required")
    if status == "rejected" and not revalidate_rejected:
        raise ValueError("rejected proposal requires explicit --revalidate-rejected")
    feedback = draft.get("feedback") or {}
    if status == "rejected" and (feedback.get("new_state") or feedback.get("new_goals")):
        raise ValueError(
            "new semantic context requires model review; mechanical replay cannot waive it"
        )
    if saved["batch"]["status"] not in {"failed", "retryable"}:
        raise ValueError("source batch must be stopped before verification")
    if saved["batch"]["terminal_outcome"] or saved["attempt"]["outcome"]:
        raise ValueError("terminal semantic outcomes require reassessment, not checkpoint replay")
    spec = saved["request_json"]
    principal = PrincipalContext.model_validate_json(json.dumps(spec["principal"]))
    config = SemanticExecutionConfig.model_validate_json(json.dumps(spec["config"]))
    sources = tuple(EvidenceId(value) for value in spec["sources"])
    routes = tuple(spec["frozen_route_event_ids"])
    database = "fyralis_gate_" + uuid.uuid4().hex[:12]
    report = {
        "source_database": source_database,
        "clone_database": database,
        "batch_id": batch_id,
        "source_checkpoint_sha256": digest(saved),
        "proposal_sha256": digest(draft["proposal"]),
        "revalidated_rejection": status == "rejected",
        "live_provider_calls": 0,
        "verifier_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "code_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "code_diff_sha256": hashlib.sha256(
            subprocess.check_output(["git", "diff", "HEAD"])
        ).hexdigest(),
        "runtime_hashes": {
            str(p): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(Path("src/fyralis").rglob("*.py"))
        },
    }
    provider = InferenceForbidden()
    started = time.monotonic()
    try:
        with psycopg.connect(dbname="postgres", autocommit=True) as admin:
            admin.execute(
                sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
                    sql.Identifier(database),
                    sql.Identifier(source_database),
                )
            )

        def connect():
            return psycopg.connect(dbname=database)

        with connect() as connection:
            before_routes = publication(connection, principal.tenant_id)
            if any(before_routes.get(route) != "pending" for route in routes):
                raise ValueError("every frozen route must be pending before replay")
            # Reclassify only the clone's nonterminal interrupted attempt. The
            # normal recovery path archives its diagnostics and reuses its snapshot.
            connection.execute(
                "UPDATE workflow_assimilation.batches SET status='retryable',completed_at=NULL "
                "WHERE tenant_id=%s AND batch_id=%s AND terminal_outcome IS NULL",
                (str(principal.tenant_id), batch_id),
            )
            connection.execute(
                "UPDATE workflow_assimilation.batch_attempts SET status='retryable' "
                "WHERE tenant_id=%s AND batch_id=%s AND attempt_number=%s AND outcome IS NULL",
                (str(principal.tenant_id), batch_id, saved["batch"]["current_attempt"]),
            )
            if status == "rejected":
                recovery = saved["recovery_json"]
                recovery["state_draft"] = {
                    **draft,
                    "atomic_joint_status": "candidate",
                    "attempt": 1,
                }
                # Revalidation must not grant credit for a review that never ran.
                recovery["state_draft"].pop("feedback", None)
                connection.execute(
                    "UPDATE workflow_assimilation.shared_identity_sessions SET recovery_json=%s "
                    "WHERE tenant_id=%s AND batch_id=%s",
                    (Jsonb(recovery), str(principal.tenant_id), batch_id),
                )
        app = compose_runtime(
            connect,
            provider,
            identity_model=provider,
            semantic_config=config,
            normal_write_capabilities=frozenset(
                {
                    RunCapability.SEARCH,
                    RunCapability.OBJECT_STATE,
                    RunCapability.GOAL,
                }
            ),
        )
        runner = SharedIdentityBatchRunner(app, provider, config)
        result = runner.run(principal, sources, route_event_ids=routes)
        if not result.acknowledged or result.batch.batch_id != batch_id:
            raise AssertionError("saved batch did not publish")
        with connect() as connection:
            after_routes = publication(connection, principal.tenant_id)
            after_effects = effects(connection)
        expected_routes = {**before_routes, **dict.fromkeys(routes, "published")}
        if after_routes != expected_routes:
            raise AssertionError("publication changed an unexpected route or missed a member")
        duplicate = runner.run(principal, sources, route_event_ids=routes)
        with connect() as connection:
            if (
                not duplicate.replayed
                or effects(connection) != after_effects
                or publication(connection, principal.tenant_id) != after_routes
            ):
                raise AssertionError("duplicate replay changed durable effects")
        report.update(
            status="passed",
            exact_route_publication=True,
            published_routes=len(routes),
            duplicate_replay_unchanged=True,
            effects=after_effects,
        )
    except Exception as error:
        report.update(status="failed", error_type=type(error).__name__, error=str(error))
        raise
    finally:
        report.update(
            elapsed_seconds=time.monotonic() - started,
            forbidden_provider_attempts=provider.attempted_calls,
            source_checkpoint_unchanged=digest(checkpoint(source_database, batch_id))
            == report["source_checkpoint_sha256"],
        )
        (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    if not report["source_checkpoint_unchanged"] or provider.attempted_calls:
        raise AssertionError("source changed or inference was requested")
    print(
        json.dumps(
            {
                k: report[k]
                for k in ("status", "published_routes", "live_provider_calls", "elapsed_seconds")
            }
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-database", required=True)
    parser.add_argument("--batch-id", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--revalidate-rejected", action="store_true")
    args = parser.parse_args()
    verify(
        args.source_database,
        args.batch_id,
        args.output,
        revalidate_rejected=args.revalidate_rejected,
    )
