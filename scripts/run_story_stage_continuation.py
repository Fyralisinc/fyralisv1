"""Resume the paired story at a passed State boundary; record question failures separately."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
import traceback
import uuid
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import sql

from fyralis.answering import QuestionNotAnswered
from fyralis_evaluation.companyyear import CorpusExecutionState
from scripts import run_changing_company_story as story
from scripts.background_learning_checkpoints import execute_checkpoint
from scripts.old_prompt_policy import use_current_repair_contract
from scripts.postgres_tools import required_executable

ROOT = story.ROOT / "artifacts/evaluation/story-stage-continuation-v1"
PRIOR = story.ROOT / "artifacts/evaluation/learning-extend-continuation-v1"
POLICY = story.ROOT / "artifacts/evaluation/changing-story-prompt-comparison-v1"


def write(path, value):
    path.write_text(json.dumps(value, indent=2, default=str) + "\n")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(source):
    manifest = json.loads((source / "manifest.json").read_text())
    assert all(sha(source / name) == digest for name, digest in manifest.items())
    return sha(source / "manifest.json")


def journal_prefix(lines, next_ordinal):
    """Cut at the completed invocation boundary, never at the already advanced failed cursor."""
    for index, line in enumerate(lines):
        event = json.loads(line)
        if (
            event["event_type"] == "run_invocation"
            and event["status"] in {"partial", "completed"}
            and event["details"].get("next_ordinal") == next_ordinal
        ):
            return lines[: index + 1]
    raise ValueError("No completed invocation for the requested checkpoint")


def attempted_question(executor, state, question, config, model):
    """A failed test question is a result; it does not prevent independent later ingestion."""
    record = {**question, "answered": False}
    try:
        answer = story.ask_question(executor, state, question, config)
    except QuestionNotAnswered as error:
        return {**record, "error": str(error)}
    before = model.calls
    replay = story.ask_question(executor, state, question, config, snapshot=answer.snapshot)
    assert replay.replayed and model.calls == before
    return {
        **record,
        "answered": True,
        "answer": answer.model_dump(mode="json"),
        "replay_call_free": True,
    }


def module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    sys.modules[name] = result
    spec.loader.exec_module(result)
    return result


class PreflightBoundary(BaseException):
    pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", choices=["baseline", "candidate"], required=True)
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--candidate-source", type=Path)
    parser.add_argument("--candidate-checkpoint", type=int, choices=[5, 7], default=5)
    parser.add_argument("--output-root", type=Path, default=ROOT)
    args = parser.parse_args()
    output_root = args.output_root.resolve()
    source = (
        PRIOR
        / args.arm
        / ("live-20260906T220251Z" if args.arm == "baseline" else "live-20260906T220239Z")
    )
    if args.candidate_source is not None:
        assert args.arm == "candidate"
        source = args.candidate_source.resolve()
    anchor = args.candidate_checkpoint if args.candidate_source is not None else 4
    manifest = verify(source)
    inherited = json.loads((source / "receipt.json").read_text())["total_calls"]
    assert 0 <= inherited < 64
    candidate = args.arm == "candidate"
    state_file = source / (f"checkpoint-{anchor}-state.json" if candidate else "state.json")
    dump_file = source / (f"checkpoint-{anchor}.dump" if candidate else "database.dump")
    expected_file = source / (f"checkpoint-{anchor}.json" if candidate else "final-state.json")
    if candidate:
        assert json.loads((source / f"review-{anchor}.json").read_text())["semantic_passed"]
    if not candidate:
        from fyralis.semantic_loop import runtime

        runtime.trusted_instructions = use_current_repair_contract(
            module(POLICY / "baseline-prompts.py", "stage_baseline_prompts")
        ).trusted_instructions
        provider_module = module(POLICY / "baseline-provider.py", "stage_baseline_provider")
        story.CodexCliProvider = provider_module.CodexCliProvider
        story._prompt = provider_module._prompt
    digest = story.source_digest()
    output_root.mkdir(parents=True, exist_ok=True)
    proof_path = output_root / f"{args.arm}-preflight.json"
    if args.authorize_live:
        proof = json.loads(proof_path.read_text())
        assert proof["preflight_passed"] and proof["physical_calls"] == 0
        assert proof["runtime_digest"] == digest and proof["source_manifest"] == manifest
        with (output_root / f"{args.arm}-live-started.json").open("x") as stream:
            json.dump({"inherited_calls": inherited, "remaining": 64 - inherited}, stream)
    run = (
        output_root
        / args.arm
        / (
            ("live-" if args.authorize_live else "preflight-")
            + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        )
    )
    run.mkdir(parents=True)
    database = "fyralis_stage_" + uuid.uuid4().hex[:12]
    url = "postgresql:///" + database
    original = json.loads(state_file.read_text())
    checkpoint_ordinal = anchor * 20 + 1 + (anchor >= 6) if candidate else 142
    assert original["next_ordinal"] == checkpoint_ordinal
    state = {
        **original,
        "runtime_digest": digest,
        "database_identity": hashlib.sha256(url.encode()).hexdigest(),
    }
    write(run / "state.json", state)
    lines = (source / "events.jsonl").read_text().splitlines(keepends=True)
    (run / "events.jsonl").write_text(
        "".join(journal_prefix(lines, checkpoint_ordinal) if candidate else lines)
    )
    config = story.CorpusExecutionConfig(
        assimilation_batch_size=20,
        search_before_finalization=True,
        provider_id="changing-company-story-v2",
        model_version="gpt-5.6-sol",
        live_model_enabled=True,
        reasoning_effort="medium",
        provider_timeout_seconds=180,
        physical_call_limit=64,
    )
    assert config.digest() == state["configuration_digest"]
    frozen = dict(
        arm=args.arm,
        source=str(source),
        source_manifest=manifest,
        dump_sha256=sha(dump_file),
        runtime_digest=digest,
        commit=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        database=database,
        inherited_calls=inherited,
        remaining_calls=64 - inherited,
        live=args.authorize_live,
        retry_question_suffix="-stage-v1",
        restored_next_ordinal=original["next_ordinal"],
    )
    write(run / "frozen.json", frozen)
    print(json.dumps({"run": str(run), "database": database}), flush=True)
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    subprocess.run(
        [
            required_executable("pg_restore"),
            "--exit-on-error",
            "--no-owner",
            "--dbname",
            url,
            str(dump_file),
        ],
        check=True,
    )

    def connect():
        return psycopg.connect(url)

    transport = story.RecordingTransport(run, limit=64 - inherited if args.authorize_live else 0)
    provider = story.CodexCliProvider(
        story.CodexCliConfig(model="gpt-5.6-sol", reasoning_effort="medium", timeout_seconds=180),
        runner=transport,
    )

    class Model(story.RecordingModel):
        def call(self, kind, request, prompt, fn):
            if not args.authorize_live:
                write(run / "first-request.json", request.model_dump(mode="json"))
                assert kind == (
                    "reconcile"
                    if candidate and anchor == 5
                    else "assimilate"
                    if candidate
                    else "question"
                )
                raise PreflightBoundary()
            return super().call(kind, request, prompt, fn)

    model = Model(provider, provider, run / "model-calls.jsonl", args.authorize_live)

    def compose():
        return story.CompanyYearCorpusExecutor.compose(
            connect,
            config=config,
            model=model,
            normal_write_capabilities=frozenset(
                {story.RunCapability.SEARCH, story.RunCapability.OBJECT_STATE}
            ),
            scientific_learning_model=model,
        )

    execution = dict(
        runtime_digest=digest,
        database_identity=state["database_identity"],
        state_path=run / "state.json",
        execution_id=state["execution_id"],
        journal_path=run / "events.jsonl",
    )
    corpus = story.LongHorizonMaterializedCorpus.model_validate_json(
        (story.CORPUS / "manifest.json").read_text()
    )
    company = corpus.companies[0]
    completed = False
    preflight = False
    failure = None
    current = CorpusExecutionState.model_validate_json(json.dumps(state))
    try:
        restored = story.inspect_database(connect, current.tenant_id)
        expected = json.loads(expected_file.read_text())
        assert all(
            restored[k] == expected[k]
            for k in ("batches", "state_versions", "active_state", "investigations")
        )
        write(run / "restore-proof.json", {"exact": True, "next_ordinal": current.next_ordinal})
        questions = json.loads((story.CORPUS / "questions.json").read_text())
        for batch in range(anchor + 1 if candidate else 7, 9):
            executor = compose()
            if candidate or batch > 7:
                if batch == 6:
                    current = execute_checkpoint(
                        executor, story.CORPUS, corpus, company, (), max_records=1, **execution
                    )
                current = execute_checkpoint(
                    executor, story.CORPUS, corpus, company, (), max_records=20, **execution
                )
            snapshot = story.inspect_database(connect, current.tenant_id)
            assert (
                current.next_ordinal == batch * 20 + 1 + (batch >= 6)
                and current.quality_stop is None
            )
            assert len(snapshot["batches"]) == batch and all(
                b["status"] == "complete" and b["members"] == 20 for b in snapshot["batches"]
            )
            # Save the State/Learning boundary before any independent evaluation question can fail.
            write(run / f"checkpoint-{batch}.json", snapshot)
            story.dump_postgres_database(url, run / f"checkpoint-{batch}.dump")
            shutil.copyfile(run / "state.json", run / f"checkpoint-{batch}-state.json")
            story.append(
                run / "stages.jsonl",
                {"batch": batch, "stage": "state_and_learning", "completed": True},
            )
            for question in (q for q in questions if q["batch"] == batch):
                retry = {**question, "id": question["id"] + "-stage-v1"}
                record = attempted_question(executor, current, retry, config, model)
                record.update(
                    id=question["id"], question_run_id=f"{current.execution_id}-{retry['id']}"
                )
                story.append(run / "answers.jsonl", record)
                story.append(
                    run / "stages.jsonl",
                    {
                        "batch": batch,
                        "stage": "question",
                        "id": question["id"],
                        "completed": record["answered"],
                    },
                )
                if question["id"] == "Q5-public":
                    reqs = [
                        r
                        for r in model.requests
                        if r["stage"] == "question"
                        and r["request"]["context"]["trigger"].get("question")
                        == question["question"]
                    ]
                    assert reqs and all(
                        "February 14" not in r["prompt"] and "ORBIT-PRIVATE-714" not in r["prompt"]
                        for r in reqs
                    )
                    assert "ORBIT-PRIVATE-714" not in json.dumps(record.get("answer", {}))
            story.review_checkpoint(run, batch)
        before = model.calls
        replay = execute_checkpoint(executor, story.CORPUS, corpus, company, (), **execution)
        assert replay.next_ordinal == 162 and model.calls == before
        completed = True
    except PreflightBoundary:
        preflight = True
    except Exception as error:
        failure = {
            "type": type(error).__name__,
            "error": str(error),
            "traceback": traceback.format_exc(),
        }
        write(run / "failure.json", failure)
    finally:
        story.dump_postgres_database(url, run / "database.dump")
        write(run / "final-state.json", story.inspect_database(connect, current.tenant_id))
        receipt = {
            **frozen,
            "preflight_passed": preflight,
            "completed": completed,
            "failure": failure,
            "physical_calls": transport.calls,
            "total_calls": inherited + transport.calls,
            "source_unchanged": verify(source) == manifest and story.source_digest() == digest,
        }
        write(run / "receipt.json", receipt)
        if not args.authorize_live:
            write(proof_path, receipt)
            with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
                admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(database)))
        write(
            run / "manifest.json",
            {str(p.relative_to(run)): sha(p) for p in sorted(run.rglob("*")) if p.is_file()},
        )
    print(json.dumps({"receipt": str(run / "receipt.json"), "failure": failure}), flush=True)
    return 0 if preflight or completed else 1


if __name__ == "__main__":
    raise SystemExit(main())
