"""Run frozen Alpen batches 38-42 on an isolated v159 clone with the v26 runtime."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import time
import traceback
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from fyralis.app import compose_runtime
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import EvidenceId, PrincipalContext, PrincipalId, TenantId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    RunCapability,
    SemanticExecutionConfig,
)
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[2]
SOURCE_BUNDLE = Path("/Users/rachinkalakheti/fyralis-company-trial-alpen/full-run-20260928-v159")
SOURCE_DATABASE = "fyralis_alpen_full_20260928_v159"
DATABASE = "fyralis_alpen_v26_five_20260928_01"
OUT = Path("/Users/rachinkalakheti/fyralis-company-trial-alpen/v26-five-20260928-01")
ORDINALS = range(38, 43)
TENANT = "tenant-alpen"
PRINCIPAL = PrincipalContext(
    tenant_id=TenantId(TENANT),
    principal_id=PrincipalId("source-trial-live-think"),
    policy_version=1,
)


def write(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2, default=str) + "\n")


def append(path: Path, value: object) -> None:
    with path.open("a") as stream:
        stream.write(json.dumps(value, default=str) + "\n")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def runtime_files() -> list[Path]:
    return [
        *sorted(
            path
            for base in (ROOT / "src/fyralis", ROOT / "migrations")
            for path in base.rglob("*")
            if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
        ),
        ROOT / "scripts/migrate.py",
        Path(__file__),
    ]


def counts(connection: psycopg.Connection) -> dict[str, int]:
    return {
        table: connection.execute(
            sql.SQL("SELECT count(*) FROM {}").format(sql.SQL(table))
        ).fetchone()[0]
        for table in (
            "evidence.items",
            "workflow_assimilation.batches",
            "semantic_runs.object_local_state_entry_versions",
            "semantic_runs.goal_versions",
            "objects.objects",
        )
    }


def connect() -> psycopg.Connection:
    return psycopg.connect("postgresql:///" + DATABASE)


def setup() -> None:
    plan_path = SOURCE_BUNDLE / "preflight.json"
    plan = json.loads(plan_path.read_text())
    batches = [plan["batches"][ordinal - 1] for ordinal in ORDINALS]
    assert [batch["ordinal"] for batch in batches] == list(ORDINALS)
    assert sum(len(batch["evidence_ids"]) for batch in batches) == 59
    assert plan["controls"]["semantic_config"]["model_version"] == "gpt-6-sol:high"

    with psycopg.connect("postgresql:///postgres", autocommit=True) as connection:
        assert not connection.execute(
            "SELECT 1 FROM pg_database WHERE datname=%s", (DATABASE,)
        ).fetchone(), "isolated database already exists"
        assert not connection.execute(
            "SELECT 1 FROM pg_stat_activity WHERE datname=%s", (SOURCE_DATABASE,)
        ).fetchone(), "paused source database has active connections"
    with psycopg.connect("postgresql:///" + SOURCE_DATABASE) as connection:
        before = counts(connection)
        assert before["evidence.items"] == 26351
        assert before["workflow_assimilation.batches"] == 37
        assert connection.execute(
            "SELECT count(*) FROM evidence.route_outbox WHERE tenant_id=%s AND status='published'",
            (TENANT,),
        ).fetchone()[0] == 590
        for batch in batches:
            assert connection.execute(
                "SELECT count(*) FROM evidence.route_outbox WHERE tenant_id=%s "
                "AND event_id=ANY(%s) AND status='pending'",
                (TENANT, batch["route_event_ids"]),
            ).fetchone()[0] == len(batch["route_event_ids"])

    OUT.mkdir(exist_ok=False)
    for base in ("src/fyralis", "migrations"):
        shutil.copytree(
            ROOT / base,
            OUT / "runtime" / base,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
    (OUT / "runtime/scripts").mkdir(parents=True)
    shutil.copy2(ROOT / "scripts/migrate.py", OUT / "runtime/scripts/migrate.py")
    shutil.copy2(Path(__file__), OUT / "qualification_v26_five.py")

    with psycopg.connect("postgresql:///postgres", autocommit=True) as connection:
        connection.execute(
            sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
                sql.Identifier(DATABASE), sql.Identifier(SOURCE_DATABASE)
            )
        )
    with connect() as connection:
        apply_migrations(connection)
        cloned = counts(connection)
    assert cloned == before, "migration changed frozen prefix counts"

    controls = dict(plan["controls"]["semantic_config"])
    controls["prompt_version"] = INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION
    controls["protocol_version"] = INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION
    config = SemanticExecutionConfig.model_validate(controls)
    write(
        OUT / "manifest.json",
        {
            "branch": subprocess.check_output(
                ["git", "branch", "--show-current"], cwd=ROOT, text=True
            ).strip(),
            "head": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
            ).strip(),
            "runtime_file_hashes": {
                str(path.relative_to(ROOT)): digest(path) for path in runtime_files()
            },
            "source_database": SOURCE_DATABASE,
            "database": DATABASE,
            "source_bundle": str(SOURCE_BUNDLE),
            "preflight_sha256": digest(plan_path),
            "batch_ordinals": list(ORDINALS),
            "batches": batches,
            "before_counts": before,
            "model": "gpt-6-sol",
            "reasoning_effort": "high",
            "timeout_seconds_per_call": 600,
            "physical_call_cap_per_batch": 3,
            "configuration": config.model_dump(mode="json"),
            "qualification_gate": (
                "All five exact route sets publish; all model and repair calls count; "
                "source-first Identity/State/Goal review finds no material unsupported "
                "claim or omission before main integration. No Learning or full v159 worker."
            ),
        },
    )
    write(OUT / "progress.json", {"status": "ready", "next_ordinal": 38})


class RecordedProvider(CodexCliProvider):
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.calls = 0
        super().__init__(
            CodexCliConfig(model="gpt-6-sol", reasoning_effort="high", timeout_seconds=600),
            diagnostic_sink=lambda value: append(folder / "events.jsonl", value),
            mcp_event_sink=lambda value: append(folder / "mcp-events.jsonl", value),
            mcp_tool_result_sink=lambda value: append(folder / "tool-results.jsonl", value),
        )

    def _run_structured_stage(self, *, prompt, schema, **kwargs):
        if self.calls >= 3:
            raise RuntimeError("three-call batch ceiling exceeded")
        self.calls += 1
        call = self.calls
        write(self.folder / f"call-{call}-request.json", {"prompt": prompt, "schema": schema})
        started = time.monotonic()
        try:
            raw = super()._run_structured_stage(prompt=prompt, schema=schema, **kwargs)
            (self.folder / f"call-{call}-response.json").write_bytes(raw)
            return raw
        finally:
            append(
                self.folder / "call-summaries.jsonl",
                {
                    "physical_call": call,
                    "stage": kwargs.get("stage_slug"),
                    "provider_wall_seconds": time.monotonic() - started,
                    "reported_usage": self.consume_reported_usage(),
                },
            )


def run() -> None:
    manifest = json.loads((OUT / "manifest.json").read_text())
    assert manifest["branch"] == subprocess.check_output(
        ["git", "branch", "--show-current"], cwd=ROOT, text=True
    ).strip()
    assert manifest["preflight_sha256"] == digest(SOURCE_BUNDLE / "preflight.json")
    config = SemanticExecutionConfig.model_validate(manifest["configuration"])
    for batch in manifest["batches"]:
        ordinal = batch["ordinal"]
        folder = OUT / f"batch-{ordinal:04d}"
        if folder.exists():
            assert (folder / "result.json").exists(), "partial prior batch requires audit"
            result = json.loads((folder / "result.json").read_text())
            assert result["batch"]["status"] == "complete", "prior batch not complete"
            continue
        for filename, expected in manifest["runtime_file_hashes"].items():
            assert digest(ROOT / filename) == expected, f"runtime changed: {filename}"
        folder.mkdir()
        with connect() as connection:
            cursor = connection.cursor(row_factory=dict_row)
            sources = cursor.execute(
                "SELECT * FROM evidence.items WHERE tenant_id=%s AND evidence_id=ANY(%s)",
                (TENANT, batch["evidence_ids"]),
            ).fetchall()
            assert len(sources) == len(batch["evidence_ids"])
            assert cursor.execute(
                "SELECT count(*) AS n FROM evidence.route_outbox WHERE tenant_id=%s "
                "AND event_id=ANY(%s) AND status='pending'",
                (TENANT, batch["route_event_ids"]),
            ).fetchone()["n"] == len(batch["route_event_ids"])
        write(folder / "original-sources.json", sources)
        write(OUT / "progress.json", {"status": "running", "batch_ordinal": ordinal})
        provider = RecordedProvider(folder)
        app = compose_runtime(
            connect,
            provider,
            identity_model=provider,
            semantic_config=config,
            normal_write_capabilities=frozenset(
                {RunCapability.SEARCH, RunCapability.OBJECT_STATE, RunCapability.GOAL}
            ),
        )
        started = time.monotonic()
        try:
            result = SharedIdentityBatchRunner(app, provider, config).run(
                PRINCIPAL,
                tuple(EvidenceId(item) for item in batch["evidence_ids"]),
                route_event_ids=tuple(batch["route_event_ids"]),
            )
            write(folder / "result.json", result.model_dump(mode="json"))
            with connect() as connection:
                cursor = connection.cursor(row_factory=dict_row)
                published = cursor.execute(
                    "SELECT event_id FROM evidence.route_outbox WHERE tenant_id=%s "
                    "AND event_id=ANY(%s) AND status='published'",
                    (TENANT, batch["route_event_ids"]),
                ).fetchall()
                after = counts(connection)
            exact = {row["event_id"] for row in published} == set(batch["route_event_ids"])
            write(
                folder / "execution-summary.json",
                {
                    "batch_ordinal": ordinal,
                    "status": result.batch.status.value,
                    "exact_route_publication": exact,
                    "physical_calls": provider.calls,
                    "wall_seconds": time.monotonic() - started,
                    "after_counts": after,
                },
            )
            if result.batch.status.value != "complete" or not exact:
                write(OUT / "progress.json", {"status": "audit_required", "batch_ordinal": ordinal})
                return
            write(OUT / "progress.json", {"status": "batch_complete", "batch_ordinal": ordinal})
        except BaseException as error:
            write(
                folder / "failure.json",
                {
                    "type": type(error).__name__,
                    "message": str(error),
                    "traceback": traceback.format_exc(),
                    "wall_seconds": time.monotonic() - started,
                },
            )
            write(OUT / "progress.json", {"status": "failed", "batch_ordinal": ordinal})
            raise
    write(
        OUT / "progress.json",
        {"status": "complete", "through_batch": manifest["batches"][-1]["ordinal"]},
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("setup", "run"))
    args = parser.parse_args()
    setup() if args.mode == "setup" else run()
