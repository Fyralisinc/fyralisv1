"""Continue the frozen Alpen route order from the isolated 42-batch prefix."""

from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
from pathlib import Path

import psycopg
from psycopg import sql

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location(
    "qualification_v26_five", HERE / "qualification_v26_five.py"
)
assert spec and spec.loader
q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)


SOURCE_DATABASE = "fyralis_alpen_v26_b39_diag_20260928"
DATABASE = "fyralis_alpen_main_continuation_20260928_04"
OUT = Path("/Users/rachinkalakheti/fyralis-company-trial-alpen/main-continuation-20260928-04")
SOURCE_BUNDLE = Path("/Users/rachinkalakheti/fyralis-company-trial-alpen/full-run-20260928-v159")


def setup() -> None:
    plan_path = SOURCE_BUNDLE / "preflight.json"
    plan = json.loads(plan_path.read_text())
    batches = plan["batches"][42:]
    assert batches and batches[0]["ordinal"] == 43
    assert [batch["ordinal"] for batch in batches] == list(range(43, len(plan["batches"]) + 1))
    with psycopg.connect("postgresql:///postgres", autocommit=True) as connection:
        existing_database = bool(connection.execute(
            "SELECT 1 FROM pg_database WHERE datname=%s", (DATABASE,)
        ).fetchone())
        assert not connection.execute(
            "SELECT 1 FROM pg_stat_activity WHERE datname=%s", (SOURCE_DATABASE,)
        ).fetchone(), "isolated source database has active connections"
    with psycopg.connect("postgresql:///" + SOURCE_DATABASE) as connection:
        assert connection.execute(
            "SELECT count(*) FROM workflow_assimilation.batches WHERE status='complete'"
        ).fetchone()[0] == 42
        assert connection.execute(
            "SELECT count(*) FROM evidence.route_outbox WHERE tenant_id=%s AND status='published'",
            (q.TENANT,),
        ).fetchone()[0] == 649
        before = q.counts(connection)

    if existing_database:
        assert OUT.is_dir() and not (OUT / "manifest.json").exists(), (
            "only an incomplete pre-model setup can be resumed"
        )
    else:
        OUT.mkdir(exist_ok=False)
    if not existing_database:
        for base in ("src/fyralis", "migrations"):
            shutil.copytree(
                q.ROOT / base,
                OUT / "runtime" / base,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
        (OUT / "runtime/scripts").mkdir(parents=True)
        shutil.copy2(q.ROOT / "scripts/migrate.py", OUT / "runtime/scripts/migrate.py")
        shutil.copy2(Path(q.__file__), OUT / "qualification_v26_five.py")
        shutil.copy2(Path(__file__), OUT / "qualification_main_continuation.py")
    else:
        assert (OUT / "runtime/src/fyralis").is_dir()
        assert (OUT / "runtime/migrations/manifest.json").is_file()
    if not existing_database:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as connection:
            connection.execute(
                sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
                    sql.Identifier(DATABASE), sql.Identifier(SOURCE_DATABASE)
                )
            )
    with psycopg.connect("postgresql:///" + DATABASE) as connection:
        q.apply_migrations(connection)
        assert q.counts(connection) == before
        for batch in batches:
            assert connection.execute(
                "SELECT count(*) FROM evidence.route_outbox WHERE tenant_id=%s "
                "AND event_id=ANY(%s) AND status='pending'",
                (q.TENANT, batch["route_event_ids"]),
            ).fetchone()[0] == len(batch["route_event_ids"])

    controls = dict(plan["controls"]["semantic_config"])
    controls["prompt_version"] = q.INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION
    controls["protocol_version"] = q.INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION
    config = q.SemanticExecutionConfig.model_validate(controls)
    q.write(
        OUT / "manifest.json",
        {
            "branch": q.subprocess.check_output(
                ["git", "branch", "--show-current"], cwd=q.ROOT, text=True
            ).strip(),
            "head": q.subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=q.ROOT, text=True
            ).strip(),
            "runtime_file_hashes": {
                str(path.relative_to(q.ROOT)): q.digest(path) for path in q.runtime_files()
            },
            "source_database": SOURCE_DATABASE,
            "database": DATABASE,
            "source_bundle": str(SOURCE_BUNDLE),
            "preflight_sha256": q.digest(plan_path),
            "batch_ordinals": [batch["ordinal"] for batch in batches],
            "batches": batches,
            "before_counts": before,
            "model": "gpt-6-sol",
            "reasoning_effort": "high",
            "timeout_seconds_per_call": 600,
            "physical_call_cap_per_batch": 3,
            "configuration": config.model_dump(mode="json"),
            "monitoring": "mechanical publication, failures, and call counts only",
        },
    )
    q.write(OUT / "progress.json", {"status": "ready", "next_ordinal": 43})


def run() -> None:
    q.DATABASE = DATABASE
    q.OUT = OUT
    q.SOURCE_BUNDLE = SOURCE_BUNDLE
    q.run()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("setup", "run"))
    mode = parser.parse_args().mode
    setup() if mode == "setup" else run()
