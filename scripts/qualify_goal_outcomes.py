"""Bounded outcome core qualification; prepared-context proof, not ingestion proof."""

import argparse
import hashlib
import json
import os
import subprocess
import uuid
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_transport import _run_process
from fyralis.providers.conversation_usage import ConversationBudget, ConversationUsage
from fyralis_evaluation.goals.outcome_cases import run_core
from scripts.migrate import apply_migrations
from scripts.qualify_capability_learning import TRANSPORT_CONFIG


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipts", type=Path, required=True)
    parser.add_argument("--resume-from", type=Path)
    parser.add_argument("--variant", choices=("main", "missing", "failed", "all"), default="all")
    parser.add_argument("--scripted", action="store_true")
    args = parser.parse_args()
    root = args.receipts.resolve()
    root.mkdir(parents=True, exist_ok=False)

    def save(name, value):
        if hasattr(value, "model_dump"):
            value = value.model_dump(mode="json")
        (root / name).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")

    budget = ConversationBudget(calls=12, input_bytes=1_200_000, input_tokens=180_000)
    if args.resume_from is not None:
        budget.usage = ConversationUsage(
            **json.loads((args.resume_from / "usage.json").read_text())
        )
    save("starting-usage.json", budget.snapshot())

    def event(value):
        budget.observe(value)
        with (root / "events.jsonl").open("a") as stream:
            stream.write(json.dumps(value, sort_keys=True) + "\n")

    def runner(command, prompt, workspace, timeout, environment=None, abort=None):
        command = (*command[:-1], *(v for item in TRANSPORT_CONFIG for v in ("-c", item)), "-")
        schema = Path(command[command.index("--output-schema") + 1]).read_bytes()
        response = Path(command[command.index("--output-last-message") + 1])
        budget.begin_call(prompt, schema)
        n = budget.snapshot()["physical_calls"]
        save(
            f"call-{n:02d}-request.json",
            {
                "prompt": prompt,
                "schema": json.loads(schema),
                "command": command,
                "timeout": timeout,
            },
        )
        try:
            result = _run_process(
                command,
                prompt,
                workspace,
                timeout,
                child_environment=environment,
                diagnostic_sink=event,
                abort=abort,
            )
            save(
                f"call-{n:02d}-process.json",
                {"returncode": result.returncode, "stdout": result.stdout, "stderr": result.stderr},
            )
            return result
        finally:
            if response.exists():
                data = response.read_bytes()
                (root / f"call-{n:02d}-response.json").write_bytes(data)
                budget.record_output(data)
            save("usage.json", budget.snapshot())

    model = CodexCliProvider(
        CodexCliConfig(timeout_seconds=90),
        runner=runner,
        tool_runner=runner,
        mcp_event_sink=event,
        mcp_tool_result_sink=event,
    )
    if args.scripted:
        from tests.goals.test_goal_outcome_core import OutcomeModel

        model = OutcomeModel()
    save(
        "manifest.json",
        {
            "head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
            "max_calls": 12,
            "input_token_threshold": 180000,
            "batch_size": 20,
            "boundary": (
                "Prepared context; actual Search/release; no source "
                "ingestion or persistence gate proof."
            ),
            "scripted": args.scripted,
            "transport": TRANSPORT_CONFIG,
            "source_sha256": {
                str(p): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(Path("src/fyralis").rglob("*.py"))
            },
        },
    )
    (root / "qualification-script.py").write_bytes(Path(__file__).read_bytes())
    (root / "source.patch").write_text(
        subprocess.check_output(["git", "diff", "--", "src"], text=True)
    )
    names = subprocess.check_output(
        ["git", "diff", "--name-only", "--", "src"], text=True
    ).splitlines()
    names += subprocess.check_output(
        ["git", "ls-files", "--others", "--exclude-standard", "src"], text=True
    ).splitlines()
    for name in names:
        target = root / "runtime-source" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(Path(name).read_bytes())
    for variant in ("main", "missing", "failed") if args.variant == "all" else (args.variant,):
        admin_dsn = os.environ.get("FYRALIS_TEST_ADMIN_DATABASE_URL", "postgresql:///postgres")
        database = "fyralis_outcome_" + uuid.uuid4().hex[:12]
        with psycopg.connect(admin_dsn, autocommit=True) as conn:
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
        dsn = make_conninfo(admin_dsn, dbname=database)

        def connect(dsn=dsn):
            return psycopg.connect(dsn)

        with connect() as conn:
            apply_migrations(conn)
        save(variant + "-database.json", {"database": database})
        try:
            result = run_core(
                connect,
                model,
                lambda name, value, variant=variant: save(variant + "-" + name + ".json", value),
                variant=variant,
            )
            save(
                variant + "-checks.json",
                {
                    "type_checks": "passed",
                    "semantic_review": "pending",
                    "result": result.model_dump(mode="json"),
                },
            )
        except Exception as error:
            save(
                "failure.json",
                {"variant": variant, "type": type(error).__name__, "message": str(error)},
            )
            raise
        finally:
            save("usage.json", budget.snapshot())


if __name__ == "__main__":
    main()
