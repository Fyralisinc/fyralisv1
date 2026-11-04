"""Clone a frozen failed story; recover only verified saved Learning bytes in the clone."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import uuid
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from fyralis.semantic_loop.learning_reference_repair import prepare_reference_repair
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    _digest,
    validate_learning_assessment_references,
)
from scripts import run_changing_company_story as story
from scripts.run_story_stage_continuation import sha, write


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--preflight", type=Path, required=True)
    parser.add_argument("--policy", choices=("old", "revised"), required=True)
    parser.add_argument("--request-ordinal", type=int)
    parser.add_argument("--response", type=Path)
    parser.add_argument("--retry-failed-response", action="store_true")
    args = parser.parse_args()
    assert not args.retry_failed_response or args.response is not None
    source = args.source.resolve()
    proof = json.loads(args.preflight.read_text())
    digest = story.source_digest()
    assert proof["completed"] and proof["source_unchanged"] and proof["runtime_digest"] == digest
    manifest = json.loads((source / "manifest.json").read_text())

    def verify():
        for relative, expected in manifest.items():
            assert sha(source / relative) == expected, relative

    verify()
    frozen = json.loads((source / "frozen.json").read_text())
    state = json.loads((source / "state.json").read_text())
    assert json.loads((source / "policy.json").read_text())["policy"] == args.policy
    recovery = None
    if args.response is not None:
        assert args.request_ordinal is not None
        path = (source / args.response).resolve()
        assert path.is_relative_to(source) and str(path.relative_to(source)) in manifest
        rows = [json.loads(x) for x in (source / "model-calls.jsonl").read_text().splitlines()]
        record = next(
            r for r in rows if r.get("ordinal") == args.request_ordinal and r["event"] == "started"
        )
        assert record["stage"] == "learning_hypothesis"
        request = LearningHypothesisRequest.model_validate_json(json.dumps(record["request"]))
        raw = path.read_bytes()
        repair = None
        output = None
        if not args.retry_failed_response:
            output = LearningHypothesisOutput.model_validate_json(raw)
            try:
                validate_learning_assessment_references(request, output)
            except ValueError:
                repair = prepare_reference_repair(request, raw)
                assert repair is not None
                # Recover only the observed punctuation failure through this path.
                assert all(
                    i.path.endswith("/quote") and len(i.issued_references) == 1
                    for i in repair.issues
                )
        recovery = dict(
            request_digest=_digest(request.model_dump(mode="json")),
            raw_sha256=sha(path),
            response=str(args.response),
            action=(
                "retry_failed_model_response"
                if args.retry_failed_response
                else "pending_exact_quote_repair"
                if repair
                else "recover_valid_saved_response"
            ),
        )
    root = (
        story.ROOT
        / "artifacts/evaluation/practical-company-story-v1"
        / ("live-recovery-" + args.policy + "-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ"))
    )
    shutil.copytree(source, root)
    database = "fyralis_temporal_recovery_" + uuid.uuid4().hex[:12]
    url = "postgresql:///" + database
    write(
        root / "recovery-fork.json",
        dict(
            source=str(source),
            source_manifest_sha256=sha(source / "manifest.json"),
            database=database,
            status="preparing",
            recovery=recovery,
        ),
    )
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    subprocess.run(
        [
            "pg_restore",
            "--no-owner",
            "--no-privileges",
            "--dbname",
            url,
            str(source / "latest.dump"),
        ],
        check=True,
    )
    with psycopg.connect(url) as c:
        story.apply_migrations(c)
    if recovery is not None:
        with psycopg.connect(url) as c, c.transaction(), c.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT * FROM semantic_runs.attempts WHERE tenant_id=%s AND "
                "request_digest=%s AND status='failed' FOR UPDATE",
                (state["tenant_id"], recovery["request_digest"]),
            )
            attempts = cur.fetchall()
            assert len(attempts) == 1
            attempt = attempts[0]
            assert attempt["response_json"] is None and attempt["repair_journal"] is None
            assert attempt["error_code"] == "provider_call_failed:CodexCliProtocolError"
            key = (state["tenant_id"], attempt["semantic_run_id"], attempt["attempt_number"])
            if args.retry_failed_response:
                recovery["failed_attempt"] = {k: str(v) for k, v in attempt.items()}
                cur.execute(
                    "DELETE FROM semantic_runs.attempts WHERE tenant_id=%s "
                    "AND semantic_run_id=%s AND attempt_number=%s AND status='failed'",
                    key,
                )
                assert cur.rowcount == 1
            elif repair is None:
                assert output is not None
                cur.execute(
                    "UPDATE semantic_runs.attempts SET status='completed', "
                    "response_json=%s::jsonb, response_digest=%s, error_code=NULL "
                    "WHERE tenant_id=%s AND "
                    "semantic_run_id=%s AND attempt_number=%s",
                    (output.model_dump_json(), _digest(output.model_dump(mode="json")), *key),
                )
            else:
                repaired_request = request.model_copy(update={"repair": repair})
                journal = dict(
                    version=1,
                    status="pending",
                    request_json=repaired_request.model_dump(mode="json"),
                    request_digest=_digest(repaired_request.model_dump(mode="json")),
                )
                cur.execute(
                    "UPDATE semantic_runs.attempts SET status='inflight', "
                    "repair_journal=%s::jsonb,error_code=NULL,completed_at=NULL WHERE "
                    "tenant_id=%s AND semantic_run_id=%s AND attempt_number=%s",
                    (json.dumps(journal), *key),
                )
            cur.execute(
                "UPDATE semantic_runs.learning_seeds SET "
                "status='testing',error_code=NULL WHERE tenant_id=%s AND seed_id=%s "
                "AND status='failed'",
                key[:2],
            )
            assert cur.rowcount == 1
            cur.execute(
                "UPDATE semantic_runs.runs SET status=%s,terminal_outcome=NULL WHERE "
                "tenant_id=%s AND semantic_run_id=%s AND status='completed'",
                ("model_inflight" if repair else "active", *key[:2]),
            )
            assert cur.rowcount == 1
            recovery["seed_id"] = attempt["semantic_run_id"]
            recovery["attempt_number"] = attempt["attempt_number"]
    write(
        root / "frozen.json",
        {
            **frozen,
            "database": database,
            "execution_id": state["execution_id"],
            "runtime_digest": digest,
            "continuation_of": str(source),
        },
    )
    write(
        root / "state.json",
        {
            **state,
            "database_identity": hashlib.sha256(url.encode()).hexdigest(),
            "runtime_digest": digest,
        },
    )
    verify()
    write(
        root / "recovery-fork.json",
        dict(
            source=str(source),
            source_manifest_sha256=sha(source / "manifest.json"),
            database=database,
            status="ready",
            source_unchanged=True,
            recovery=recovery,
            inherited_physical_calls=len(list(source.glob("physical-*"))),
            continuation_runtime_digest=digest,
        ),
    )
    write(
        root / "manifest.json",
        {
            str(p.relative_to(root)): sha(p)
            for p in root.rglob("*")
            if p.is_file() and p.name != "manifest.json"
        },
    )
    print(root)


if __name__ == "__main__":
    main()
