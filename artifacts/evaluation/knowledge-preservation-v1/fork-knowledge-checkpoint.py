"""Create a separately journaled, migrated clone for an authorized story continuation."""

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

from scripts import run_changing_company_story as story
from scripts.migrate import apply_migrations
story.CORPUS = Path("benchmarks/knowledge_preservation_v1").resolve()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--checkpoint", type=int, required=True, choices=range(1, 9))
    parser.add_argument("--preflight", type=Path, required=True)
    args = parser.parse_args()
    proof = json.loads(args.preflight.read_text())
    digest = story.source_digest()
    assert proof["completed"] and proof["runtime_digest"] == digest
    source = args.source.resolve()
    source_manifest = json.loads((source / "manifest.json").read_text())
    for relative, expected in source_manifest.items():
        assert hashlib.sha256((source / relative).read_bytes()).hexdigest() == expected, relative
    original = json.loads((source / "frozen.json").read_text())
    state = json.loads((source / f"checkpoint-{args.checkpoint}-state.json").read_text())
    assert state["next_ordinal"] == next(s["next_ordinal"] for s in json.loads((story.CORPUS / "trajectory.json").read_text())["stages"] if s["batch"] == args.checkpoint)
    root = Path("artifacts/evaluation/practical-company-story-v1") / datetime.now(UTC).strftime(
        f"live-meaning-checkpoint{args.checkpoint}-%Y%m%dT%H%M%SZ"
    )
    root.mkdir(parents=True, exist_ok=False)
    database = "fyralis_meaning_story_" + uuid.uuid4().hex[:12]
    url = "postgresql:///" + database
    provenance = {
        "source": str(source),
        "checkpoint": args.checkpoint,
        "source_manifest_sha256": hashlib.sha256(
            (source / "manifest.json").read_bytes()
        ).hexdigest(),
        "dump_sha256": hashlib.sha256(
            (source / f"checkpoint-{args.checkpoint}.dump").read_bytes()
        ).hexdigest(),
        "source_database": original["database"],
        "clone_database": database,
        "preflight": str(args.preflight.resolve()),
        "prefix_runtime_digest": state["runtime_digest"],
        "continuation_runtime_digest": digest,
        "status": "preparing",
    }
    (root / "fork.json").write_text(json.dumps(provenance, indent=2))
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    subprocess.run(
        [
            "pg_restore",
            "--no-owner",
            "--no-privileges",
            "--dbname",
            url,
            str(source / f"checkpoint-{args.checkpoint}.dump"),
        ],
        check=True,
    )
    with psycopg.connect(url) as connection:
        apply_migrations(connection)
    for batch in range(1, args.checkpoint + 1):
        shutil.copyfile(source / f"checkpoint-{batch}.json", root / f"checkpoint-{batch}.json")
        shutil.copyfile(
            source / f"checkpoint-{batch}-state.json", root / f"checkpoint-{batch}-state.json"
        )
    questions = json.loads((story.CORPUS / "questions.json").read_text())
    answers = []
    for q in questions:
        if q["batch"] <= args.checkpoint:
            path = source / (q["id"] + "-answer.json")
            shutil.copyfile(path, root / path.name)
            answers.append(json.loads(path.read_text()))
    (root / "answers.jsonl").write_text("".join(json.dumps(row) + "\n" for row in answers))
    (root / "model-calls.jsonl").touch()
    frozen = {
        **original,
        "database": database,
        "execution_id": state["execution_id"],
        "runtime_digest": digest,
        "continuation_of": str(source),
        "starting_checkpoint": args.checkpoint,
    }
    (root / "frozen.json").write_text(json.dumps(frozen, indent=2))
    (root / "state.json").write_text(
        json.dumps(
            {
                **state,
                "database_identity": hashlib.sha256(url.encode()).hexdigest(),
                "runtime_digest": digest,
            },
            indent=2,
        )
    )
    for relative, expected in source_manifest.items():
        assert hashlib.sha256((source / relative).read_bytes()).hexdigest() == expected, relative
    (root / "fork.json").write_text(
        json.dumps({**provenance, "status": "ready", "source_files_unchanged": True}, indent=2)
    )
    print(root.resolve())


if __name__ == "__main__":
    main()
