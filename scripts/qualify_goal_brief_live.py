"""Bounded founder brief screen over a disposable read-only Alpen snapshot."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

GOALS = {
    "audit": "goal:10f757cdd29afa38401af81fa36e5282",
    "roadmap": "goal:00edc6ce72ef27a8e0e79e08d9b36bdd",
    "funding": "goal:0042ade930e948d764cbcadd0f9bb88f",
}
LIMIT = 12


def save(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as stream:
        json.dump(value, stream, indent=2, sort_keys=True, default=str)
        stream.write("\n")
    path.chmod(0o600)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot_migrations(bundle: Path, connection, donor: Path) -> Path:
    """Preserve checksum-qualified snapshot history before current isolated additions."""
    current = bundle / "runtime/migrations"
    manifest = json.loads((current / "manifest.json").read_text())
    source_manifest = json.loads((donor / "manifest.json").read_text())
    applied = dict(
        (path, checksum)
        for path, checksum in connection.execute(
            "SELECT migration_id,checksum FROM fyralis_migrations.applied_migrations"
        )
    )
    paths = {p for c in manifest["components"] for p in c["migrations"]}
    extra = sorted(set(applied) - paths)
    assert set(extra) <= {
        "retrieval/004_bounded_state_cache.sql",
        "semantic_runs/076_journal_vacuum.sql",
        "workflow_assimilation/008_recovery_vacuum.sql",
    }
    for path, checksum in applied.items():
        assert sha((current if path in paths else donor) / path) == checksum
    target = bundle / "snapshot-migrations"
    shutil.copytree(current, target)
    for path in extra:
        shutil.copy2(donor / path, target / path)
    for component in manifest["components"]:
        source = next(c for c in source_manifest["components"] if c["name"] == component["name"])
        prefix = [p for p in source["migrations"] if p in applied]
        assert set(prefix) == {p for p in applied if p.startswith(component["name"] + "/")}
        component["migrations"] = prefix + [p for p in component["migrations"] if p not in applied]
    (target / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    save(
        bundle / "snapshot-migration-compatibility.json",
        {
            "original_applied_checksums": applied,
            "extra_preserved": extra,
            "donor": str(donor),
            "original_and_current_migrations_unchanged": True,
            "changes_apply_only_to_disposable_database": True,
        },
    )
    return target


class Calls:
    def __init__(self, bundle: Path, stage: str) -> None:
        from fyralis.providers.conversation_usage import ConversationBudget, ConversationUsage

        self.bundle, self.stage = bundle, stage
        self.directory = bundle
        self.lock = threading.Lock()
        self.ledger = json.loads((bundle / "budget.json").read_text())
        assert self.ledger["status"] in {"prepared", "active"}
        self.limit = self.ledger["max_physical_calls"]
        assert 1 <= self.limit <= LIMIT
        self.budget = ConversationBudget(
            calls=self.limit, input_bytes=32_000_000, input_tokens=2_000_000
        )
        self.budget.usage = ConversationUsage(**self.ledger["usage"])
        assert self.budget.usage.physical_calls == len(self.ledger["reservations"])

    def persist(self) -> None:
        self.ledger["usage"] = self.budget.snapshot()
        temporary = self.bundle / "budget-next.json"
        with temporary.open("w") as stream:
            json.dump(self.ledger, stream, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.chmod(0o600)
        os.replace(temporary, self.bundle / "budget.json")

    def event(self, value: dict) -> None:
        with self.lock:
            self.budget.observe(value)
            with (self.directory / "events.jsonl").open("a") as stream:
                stream.write(json.dumps(value, default=str) + "\n")
            self.persist()

    def invoke(self, command, prompt, workspace, timeout, environment=None, abort=None):
        from fyralis.providers.codex_transport import _run_process

        schema = Path(command[command.index("--output-schema") + 1]).read_bytes()
        self.budget.begin_call(prompt, schema)
        ordinal = self.budget.usage.physical_calls
        assert ordinal <= self.limit and self.ledger["status"] != "closed"
        self.directory = self.bundle / f"call-{ordinal:02d}-{self.stage}"
        self.directory.mkdir(mode=0o700)
        save(
            self.directory / "request.json",
            {
                "prompt": prompt,
                "schema": json.loads(schema),
                "timeout": timeout,
                "executable": command[0],
                "stage": self.stage,
            },
        )
        self.ledger["status"] = "active"
        self.ledger["reservations"].append(
            {
                "ordinal": ordinal,
                "stage": self.stage,
                "at": datetime.now(UTC).isoformat(),
                "request_sha256": sha(self.directory / "request.json"),
            }
        )
        self.persist()
        print(
            json.dumps({"dispatch": ordinal, "stage": self.stage, "limit": self.limit}), flush=True
        )
        started = time.monotonic()
        try:
            return _run_process(
                command,
                prompt,
                workspace,
                timeout,
                child_environment=environment,
                abort=abort,
                diagnostic_sink=self.event,
                interaction_sink=self.event,
            )
        finally:
            response = Path(command[command.index("--output-last-message") + 1])
            if response.exists():
                output = self.directory / "response.json"
                output.write_bytes(response.read_bytes())
                output.chmod(0o600)
                self.budget.record_output(response.read_bytes())
            save(
                self.directory / "usage.json",
                {
                    "elapsed_seconds": time.monotonic() - started,
                    "cumulative_usage": self.budget.snapshot(),
                },
            )
            self.persist()


def prepare(args) -> None:
    import psycopg
    from psycopg import sql

    frozen = args.bundle / "runtime"
    if args.bundle.exists():
        # Recover the observed dependency-import failure before ledger/target creation only.
        assert not (args.bundle / "budget.json").exists()
        assert not (args.bundle / "target.json").exists()
        hashes = json.loads((args.bundle / "source-freeze.json").read_text())
        assert all(sha(frozen / p) == h == sha(args.workspace / p) for p, h in hashes.items())
        save(args.bundle / "preparation-resume.json", {"physical_calls": 0})
        shutil.copy2(Path(__file__), args.bundle / "harness-recovered.py")
    else:
        args.bundle.mkdir(mode=0o700, parents=True, exist_ok=False)
        hashes = {}
        for path in sorted((args.workspace / "src").rglob("*")):
            if path.is_file() and path.suffix in {".py", ".md", ".json"}:
                relative = path.relative_to(args.workspace)
                destination = frozen / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, destination)
                hashes[str(relative)] = sha(destination)
        save(args.bundle / "source-freeze.json", hashes)
        shutil.copy2(Path(__file__), args.bundle / "harness.py")
    sys.path.insert(0, str(frozen / "src"))
    from fyralis.app.migrations import load_migration_bundle
    from fyralis.evidence.signal_types import signal_type_catalog
    from fyralis.providers import CodexCliConfig
    from fyralis.providers.conversation_usage import ConversationBudget

    migrations = load_migration_bundle(args.workspace / "migrations")
    for relative in ("manifest.json", *migrations.migration_paths):
        destination = frozen / "migrations" / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(args.workspace / "migrations" / relative, destination)
    assert (
        load_migration_bundle(frozen / "migrations").migration_set_digest
        == migrations.migration_set_digest
    )
    catalog = signal_type_catalog()
    save(
        args.bundle / "resource-preflight.json",
        {
            "signal_catalog_version": catalog.version,
            "digest": catalog.digest,
            "migration_digest": migrations.migration_set_digest,
            "physical_calls": 0,
        },
    )
    config = CodexCliConfig(model="gpt-6-sol", reasoning_effort="high", timeout_seconds=600)
    save(
        args.bundle / "transport.json",
        {
            "model": config.model,
            "reasoning_effort": config.reasoning_effort,
            "executable": config.executable,
            "sha256": sha(Path(config.executable)),
            "version": subprocess.run(
                [config.executable, "--version"], check=True, capture_output=True, text=True
            ).stdout.strip(),
        },
    )
    save(
        args.bundle / "budget.json",
        {
            "authorization": args.authorization,
            "max_physical_calls": args.max_physical_calls,
            "requires_source_preflight": args.snapshot_bundle is not None,
            "status": "prepared",
            "reservations": [],
            "usage": ConversationBudget(
                calls=args.max_physical_calls, input_bytes=32_000_000, input_tokens=2_000_000
            ).snapshot(),
        },
    )
    target = args.target_database
    if args.snapshot_bundle is not None:
        snapshot_record = json.loads((args.snapshot_bundle / "snapshot.json").read_text())
        archive = args.snapshot_bundle / "company.snapshot.dump"
        assert sha(archive) == snapshot_record["archive_sha256"]
        assert archive.stat().st_size == snapshot_record["archive_bytes"]
        assert snapshot_record["source_read_only"] and snapshot_record["source_writes"] == 0
        save(args.bundle / "snapshot.json", snapshot_record)
        save(
            args.bundle / "snapshot-reuse.json",
            {
                "original_bundle": str(args.snapshot_bundle),
                "archive": str(archive),
                "sha256_verified": True,
                "same_historical_company_snapshot": True,
                "old_budget_sha256": sha(args.snapshot_bundle / "budget.json"),
            },
        )
    else:
        archive = args.bundle / "company.snapshot.dump"
        prepare_snapshot(args, archive)
    with psycopg.connect(dbname="postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(target)))
        oid = admin.execute("SELECT oid FROM pg_database WHERE datname=%s", (target,)).fetchone()[0]
    save(
        args.bundle / "target.json",
        {
            "database": target,
            "oid": oid,
            "full_snapshot": True,
            "purpose": "disposable isolated qualification; no workers or paused continuation",
        },
    )
    subprocess.run(
        [
            "/opt/homebrew/bin/pg_restore",
            "--exit-on-error",
            "--no-owner",
            "--no-acl",
            "-d",
            target,
            str(archive),
        ],
        check=True,
    )
    with psycopg.connect(dbname=target) as connection:
        from fyralis.app.migrations import apply_migrations

        compatible = snapshot_migrations(args.bundle, connection, args.source_migrations)
        apply_migrations(connection, load_migration_bundle(compatible))
        connection.execute("ANALYZE")
        goals = connection.execute(
            "SELECT record FROM semantic_runs.goal_versions "
            "WHERE goal_id=ANY(%s) ORDER BY goal_id,version",
            (list(GOALS.values()),),
        ).fetchall()
        save(args.bundle / "original-goals.json", [row[0] for row in goals])
        source_ids = sorted({e for row in goals for e in row[0]["supporting_evidence_ids"]})
        sources = connection.execute(
            "SELECT evidence_id,content,source_created_at,source_updated_at,source_locator "
            "FROM evidence.items "
            "WHERE evidence_id=ANY(%s) ORDER BY source_created_at,evidence_id",
            (source_ids,),
        ).fetchall()
        save(
            args.bundle / "supporting-sources.json",
            [
                dict(
                    zip(
                        [
                            "evidence_id",
                            "content",
                            "source_created_at",
                            "source_updated_at",
                            "source_locator",
                        ],
                        row,
                        strict=True,
                    )
                )
                for row in sources
            ],
        )
        save(
            args.bundle / "snapshot-counts.json",
            dict(
                connection.execute(
                    "SELECT 'evidence',count(*) FROM evidence.items UNION ALL "
                    "SELECT 'goals',count(*) FROM semantic_runs.goal_entries UNION ALL "
                    "SELECT 'state_versions',count(*) "
                    "FROM semantic_runs.object_local_state_entry_versions"
                )
            ),
        )
    print(json.dumps({"prepared": str(args.bundle), "target": target}), flush=True)


def prepare_snapshot(args, archive: Path) -> None:
    import psycopg

    with psycopg.connect(
        dbname=args.source_database,
        options="-c default_transaction_read_only=on",
        application_name="goal-brief-readonly-freeze",
    ) as owner:
        owner.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        snapshot = owner.execute("SELECT pg_export_snapshot()").fetchone()[0]
        source_oid, size = owner.execute(
            "SELECT oid,pg_database_size(oid) FROM pg_database WHERE datname=current_database()"
        ).fetchone()
        subprocess.run(
            [
                "/opt/homebrew/bin/pg_dump",
                "-Fc",
                "--no-owner",
                "--no-acl",
                "--snapshot=" + snapshot,
                "-d",
                args.source_database,
                "-f",
                str(archive),
            ],
            check=True,
        )
        archive.chmod(0o600)
        save(
            args.bundle / "snapshot.json",
            {
                "database": args.source_database,
                "oid": source_oid,
                "snapshot": snapshot,
                "source_read_only": True,
                "bytes": size,
                "archive_sha256": sha(archive),
                "archive_bytes": archive.stat().st_size,
                "source_writes": 0,
            },
        )


def run(args) -> None:
    runtime_name, freeze_name = {
        "initial": ("runtime", "source-freeze.json"),
        "v6": ("candidate-runtime", "candidate-source-freeze.json"),
        "v8": ("v8-runtime", "v8-source-freeze.json"),
    }[args.revision]
    runtime_root = args.bundle / runtime_name
    freeze_path = args.bundle / freeze_name
    hashes = json.loads(freeze_path.read_text())
    assert all(sha(runtime_root / p) == h for p, h in hashes.items())
    assert (args.bundle / "independent-review.json").is_file()
    sys.path.insert(0, str(runtime_root / "src"))
    import psycopg

    from fyralis.app import compose_runtime
    from fyralis.app.goal_briefs import GoalBriefRefreshRequest, refresh_goal_brief
    from fyralis.foundation import PrincipalContext, PrincipalId, TenantId
    from fyralis.providers import CodexCliConfig, CodexCliProvider
    from fyralis.providers.goal_gap_wire import GUIDANCE
    from fyralis.semantic_loop import SemanticExecutionConfig

    target = json.loads((args.bundle / "target.json").read_text())["database"]

    def connect():
        return psycopg.connect(dbname=target, application_name="goal-brief-isolated-screen")

    viewer = PrincipalContext(
        tenant_id=TenantId("tenant-alpen"),
        principal_id=PrincipalId("source-trial-live-think"),
        policy_version=1,
    )
    stage = args.goal + ("-" + args.revision if args.revision != "initial" else "")
    prefix = "v8-" if args.revision == "v8" else ""
    preflight = args.mode == "preflight"
    if preflight:
        stage += "-preflight"
    command_stage = stage
    if args.complete_next:
        stage += "-next"
    calls = Calls(args.bundle, stage)

    def stop_before_inference(command, prompt, workspace, timeout, environment=None, abort=None):
        assert delivered
        contract = next(
            line for line in GUIDANCE.splitlines() if line.startswith("GOAL_GAP_CONTRACT")
        )
        assert contract in prompt
        assert all(
            item.content in prompt
            or json.dumps(item.content, ensure_ascii=False)[1:-1] in prompt
            or json.dumps(item.content)[1:-1] in prompt
            for item in delivered
        )
        assert all(
            value.isoformat() in prompt
            for item in delivered
            for value in (item.source_created_at, item.source_updated_at)
            if value is not None
        )
        save(
            args.bundle / (prefix + "rendered-source-preflight.json"),
            {
                "physical_calls": 0,
                "all_original_bodies_in_rendered_prompt": True,
                "original_created_and_updated_timestamps_in_prompt": True,
                "runtime_sha256": sha(freeze_path),
                "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
            },
        )
        raise RuntimeError("Intentional stop: original source delivery proved before inference")

    delivered = []
    provider = CodexCliProvider(
        CodexCliConfig(model="gpt-6-sol", reasoning_effort="high", timeout_seconds=600),
        runner=stop_before_inference if preflight else calls.invoke,
        tool_runner=stop_before_inference if preflight else calls.invoke,
        mcp_event_sink=calls.event,
        mcp_tool_result_sink=calls.event,
    )

    def allow(p, g):
        return p == viewer and g.goal_id in GOALS.values()

    app = compose_runtime(
        connect,
        provider,
        goal_gap_authorizer=allow,
        goal_gap_reader_authorizer=allow,
        goal_next_authorizer=allow,
        goal_gap_config=SemanticExecutionConfig(
            provider_id="codex-cli", model_version="gpt-6-sol:high"
        ),
    )
    goal_id = GOALS[args.goal]
    before = app.goal_gaps.get(viewer, goal_id)
    if not preflight and calls.ledger.get("requires_source_preflight"):
        native = json.loads((args.bundle / (prefix + "native-source-preflight.json")).read_text())
        rendered = json.loads(
            (args.bundle / (prefix + "rendered-source-preflight.json")).read_text()
        )
        assert native["all_original_bodies_delivered"] and native["physical_calls"] == 0
        assert native["goal_version"] == before.goal.version_id
        assert rendered["all_original_bodies_in_rendered_prompt"]
        assert rendered["runtime_sha256"] == sha(freeze_path)
        assert rendered["physical_calls"] == 0
    if preflight:
        original_deliberate = provider.deliberate

        def require_support(request):
            assert request.allow_goal_gap
            expected = app.retrieval.hydrate_evidence(
                viewer.tenant_id,
                viewer,
                request.context.snapshot,
                before.goal.supporting_evidence_ids,
            )
            visible = {item.handle: item for item in request.context.visible_evidence}
            assert expected.evidence and all(
                item.handle in visible
                and visible[item.handle].content == item.content
                and visible[item.handle].source_created_at == item.source_created_at
                and visible[item.handle].source_updated_at == item.source_updated_at
                for item in expected.evidence
            )
            delivered.extend(expected.evidence)
            save(
                args.bundle / (prefix + "native-source-preflight.json"),
                {
                    "physical_calls": 0,
                    "goal_version": before.goal.version_id,
                    "all_original_bodies_delivered": True,
                    "source_timestamps": [
                        {
                            "handle": item.handle.token,
                            "source_created_at": item.source_created_at,
                            "source_updated_at": item.source_updated_at,
                        }
                        for item in expected.evidence
                    ],
                    "budget": request.context.budget_report.model_dump(mode="json"),
                },
            )
            return original_deliberate(request)

        provider.deliberate = require_support
    command = GoalBriefRefreshRequest(
        command_id="live-founder-brief:" + command_stage,
        expected_goal_version_id=before.goal.version_id,
    )
    save(args.bundle / (stage + "-before.json"), before.model_dump(mode="json"))
    try:
        value = refresh_goal_brief(
            app.goal_gaps,
            None if args.assessment_only or preflight else app.goal_next,
            viewer,
            goal_id,
            command,
        )
        after = app.goal_gaps.get(viewer, goal_id)
        next_value = (
            app.goal_next.read(viewer, goal_id, value.next_run_id) if value.next_run_id else None
        )
        save(
            args.bundle / (stage + "-result.json"),
            {
                "command": command.model_dump(mode="json"),
                "result": value.model_dump(mode="json"),
                "view": after.model_dump(mode="json"),
                "next": next_value.model_dump(mode="json") if next_value else None,
            },
        )
        if value.refresh.status == "completed" and value.next_status in {
            "completed",
            "needs_adoption",
            "unavailable",
        }:
            used = calls.budget.usage.physical_calls
            replay = refresh_goal_brief(
                app.goal_gaps,
                None if args.assessment_only else app.goal_next,
                viewer,
                goal_id,
                command,
            )
            assert calls.budget.usage.physical_calls == used
            assert replay.refresh.assessment_id == value.refresh.assessment_id
            assert replay.next_run_id == value.next_run_id
            save(
                args.bundle / (stage + "-replay.json"),
                {
                    "physical_calls_before": used,
                    "physical_calls_after": used,
                    "same_assessment_and_next": True,
                    "goal_intent_and_version_unchanged": before.goal == after.goal,
                },
            )
        print(
            json.dumps(
                {
                    "stage": args.goal,
                    "result": value.model_dump(mode="json"),
                    "used": calls.budget.usage.physical_calls,
                }
            ),
            flush=True,
        )
    except Exception as exc:
        save(
            args.bundle / (stage + "-failure.json"),
            {
                "error": type(exc).__name__,
                "message": str(exc),
                "usage": calls.budget.snapshot(),
            },
        )
        if (
            not preflight
            or not (args.bundle / (prefix + "rendered-source-preflight.json")).exists()
        ):
            raise
        print(json.dumps({"source_preflight": "passed", "physical_calls": 0}), flush=True)
    finally:
        calls.persist()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "preflight", "run"))
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--workspace", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--source-database", default="fyralis_alpen_20261001_cont241")
    parser.add_argument("--target-database", default="fyralis_goal_brief_live_20261013_01")
    parser.add_argument("--snapshot-bundle", type=Path)
    parser.add_argument(
        "--max-physical-calls", type=int, choices=range(1, LIMIT + 1), default=LIMIT
    )
    parser.add_argument(
        "--authorization", default="User go for it after explicit up-to-12 live-call request"
    )
    parser.add_argument(
        "--source-migrations",
        type=Path,
        default=Path(
            "/Users/rachinkalakheti/fyralis-company-trial-alpen/"
            "main-continuation-20261001-271/runtime/migrations"
        ),
    )
    parser.add_argument("--goal", choices=tuple(GOALS))
    parser.add_argument("--revision", choices=("initial", "v6", "v8"), default="initial")
    parser.add_argument("--assessment-only", action="store_true")
    parser.add_argument("--complete-next", action="store_true")
    args = parser.parse_args()
    if args.mode == "prepare":
        prepare(args)
    else:
        assert args.goal is not None
        run(args)


if __name__ == "__main__":
    main()
