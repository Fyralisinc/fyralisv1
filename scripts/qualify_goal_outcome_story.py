"""Bounded final source-to-outcome qualification in a disposable local database."""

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
from fyralis_evaluation.goals.outcome_story import run_story
from scripts.migrate import apply_migrations
from scripts.qualify_capability_learning import TRANSPORT_CONFIG


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipts", type=Path, required=True)
    parser.add_argument("--resume-from", type=Path)
    parser.add_argument("--scripted", action="store_true")
    parser.add_argument("--republish-observation", action="store_true")
    args = parser.parse_args()
    root = args.receipts.resolve()
    root.mkdir(parents=True, exist_ok=False)

    def save(name, value):
        if hasattr(value, "model_dump"):
            value = value.model_dump(mode="json")
        (root / name).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")

    budget = ConversationBudget(calls=32, input_bytes=1_600_000, input_tokens=1_000_000)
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
        CodexCliConfig(timeout_seconds=300),
        runner=runner,
        tool_runner=runner,
        mcp_event_sink=event,
        mcp_tool_result_sink=event,
    )
    if args.scripted:
        from fyralis_evaluation.goals.outcome_cases import BASELINE
        from tests.goals.test_goal_outcome_core import OutcomeModel
        from tests.goals.test_goal_outcome_source_flow import SourceOutcomeModel

        class StoryModel(OutcomeModel):
            model_version = "scripted-outcome-story-v1"

            def identify(self, context):
                raise AssertionError("Shared identity must own the source batch")

            identity = SourceOutcomeModel()

            def reconcile_identity_batch(self, *args, **kwargs):
                result = self.identity.reconcile_identity_batch(*args, **kwargs)
                if result.goal_updates:
                    result = result.model_copy(
                        update={
                            "goal_updates": tuple(
                                g.model_copy(update={"desired_state": BASELINE.target})
                                for g in result.goal_updates
                            ),
                            "objects": tuple(
                                o.model_copy(
                                    update={
                                        "beliefs": tuple(
                                            b.model_copy(
                                                update={
                                                    "statement": (
                                                        "Project Atlas baseline conversion "
                                                        "is 18 percent and "
                                                        "deployment takes 24 days. "
                                                        "The approved rollout "
                                                        "is not recorded as completed."
                                                    )
                                                }
                                            )
                                            for b in o.beliefs
                                        )
                                    }
                                )
                                for o in result.objects
                            ),
                        }
                    )
                return result

        model = StoryModel()

    def calls():
        return (
            len(model.requests) + model.identity.shared_calls
            if args.scripted
            else budget.snapshot()["physical_calls"]
        )

    save(
        "manifest.json",
        {
            "head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
            "max_calls": 32,
            "timeout_seconds": 300,
            "input_token_threshold": 1000000,
            "resume_from": str(args.resume_from.resolve()) if args.resume_from else None,
            "republish_observation": args.republish_observation,
            "batch_size": 20,
            "boundary": (
                "Synthetic source discovery through HTTP outcome/correction and feedback; "
                "single-story canary, not full company/Learning qualification."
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
    (root / "scenario.py").write_bytes(
        Path("fyralis_evaluation/goals/outcome_story.py").read_bytes()
    )
    for name in ("src/fyralis/semantic_loop/prompts.py", "src/fyralis/providers/codex_cli.py"):
        current = Path(name).read_bytes()
        main = subprocess.check_output(["git", "show", "main:" + name])
        save(
            Path(name).stem + "-provenance.json",
            {
                "candidate_sha256": hashlib.sha256(current).hexdigest(),
                "main_sha256": hashlib.sha256(main).hexdigest(),
                "matches_main": current == main,
                "note": (
                    "Candidate includes implemented Goal/capability/outcome contracts "
                    "beyond main. Frozen candidate is the qualification target."
                ),
            },
        )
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
    admin_dsn = os.environ.get("FYRALIS_TEST_ADMIN_DATABASE_URL", "postgresql:///postgres")
    if args.resume_from is not None:
        database = json.loads((args.resume_from / "database.json").read_text())["database"]
        if not database.startswith("fyralis_outcome_story_"):
            raise ValueError("Resume requires a local canary database")
    else:
        database = "fyralis_outcome_story_" + uuid.uuid4().hex[:12]
        with psycopg.connect(admin_dsn, autocommit=True) as conn:
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    dsn = make_conninfo(admin_dsn, dbname=database)

    def connect():
        return psycopg.connect(dsn)

    with connect() as conn:
        apply_migrations(conn)
    save("database.json", {"database": database, "preserved": True})
    checkpoints = {}
    parent = args.resume_from
    while parent is not None:
        if json.loads((parent / "database.json").read_text())["database"] != database:
            raise ValueError("Checkpoint belongs to another database")
        for name in (
            "continuation",
            "draft",
            "accepted",
            "observation",
            "injected-crash",
            "assessment",
            "feedback-gap",
            "feedback-next",
            "correction",
            "revised-assessment",
        ):
            path = parent / (name + ".json")
            if name not in checkpoints and path.exists():
                checkpoints[name] = json.loads(path.read_text())
        manifest = json.loads((parent / "manifest.json").read_text())
        previous = manifest.get("resume_from")
        parent = Path(previous) if previous and not manifest.get("republish_observation") else None
    if args.republish_observation:
        checkpoints = {k: v for k, v in checkpoints.items() if k in {"draft", "accepted"}}
    try:
        result = run_story(
            connect,
            model,
            lambda name, value: save(name + ".json", value),
            calls=calls,
            next_command_id=(root.name + ":next") if args.resume_from else "initial-next",
            checkpoints=checkpoints,
            republish_observation=args.republish_observation,
        )
        save("checks.json", result)
    except Exception as error:
        import traceback

        save(
            "failure.json",
            {
                "type": type(error).__name__,
                "message": str(error),
                "traceback": traceback.format_exc(),
            },
        )
        raise
    finally:
        save("usage.json", budget.snapshot())


if __name__ == "__main__":
    main()
